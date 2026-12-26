from __future__ import annotations

import hashlib
from typing import Callable, Optional

from .batch_aggregator import aggregate_batch
from .batch_report import enrich_batch_with_gemini
from .cache import ReviewCache, compute_game_id
from .config import Settings
from .engine import analyze_game
from .models import BatchAnalyzeRequest, BatchReport, GameReview
from .openings import OpeningBook

ProgressCallback = Callable[[dict], None]


def compute_batch_id(req: BatchAnalyzeRequest) -> str:
    keys = sorted(compute_game_id(g.pgn, req.depth) for g in req.games)
    raw = f"{req.username.strip().lower()}|d={req.depth}|f={req.filter_time_class}|{'-'.join(keys)}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def run_batch_analysis(
    *,
    req: BatchAnalyzeRequest,
    settings: Settings,
    cache: ReviewCache,
    opening_book: OpeningBook,
    on_progress: Optional[ProgressCallback] = None,
) -> BatchReport:
    total = len(req.games)
    results: list[tuple] = []
    cached_hits = 0

    for idx, g_inp in enumerate(req.games):
        gid = compute_game_id(g_inp.pgn, req.depth)
        label = g_inp.opponent or f"Game {idx + 1}"
        cached = cache.get(gid)
        if cached is not None:
            cached_hits += 1
            results.append((g_inp, cached))
            if on_progress:
                overall = int(((idx + 1) / total) * 86)
                on_progress(
                    {
                        "stage": "analyzing",
                        "game_index": idx + 1,
                        "total_games": total,
                        "game_percent": 100,
                        "overall_percent": overall,
                        "cached_hits": cached_hits,
                        "label": label,
                        "cache_hit": True,
                    }
                )
            continue

        def _game_progress(p: dict, _idx: int = idx, _label: str = label) -> None:
            if not on_progress:
                return
            gp = int(p.get("percent", 0))
            overall = int(((_idx + gp / 100.0) / total) * 86)
            on_progress(
                {
                    "stage": "analyzing",
                    "game_index": _idx + 1,
                    "total_games": total,
                    "game_percent": gp,
                    "overall_percent": min(86, overall),
                    "cached_hits": cached_hits,
                    "label": _label,
                    "cache_hit": False,
                }
            )

        try:
            review: GameReview = analyze_game(
                pgn_text=g_inp.pgn,
                settings=settings,
                depth=req.depth,
                use_gemini=False,  # Meta-coach runs once over aggregated batch stats
                source="chesscom",
                game_url=g_inp.url,
                opening_book=opening_book,
                on_progress=_game_progress,
            )
            cache.put(review)
            results.append((g_inp, review))
        except Exception:
            # Skip unparseable game without breaking the whole batch
            continue

    if not results:
        raise ValueError("None of the selected games could be analyzed.")

    if on_progress:
        on_progress(
            {
                "stage": "aggregating",
                "game_index": total,
                "total_games": total,
                "game_percent": 100,
                "overall_percent": 90,
                "cached_hits": cached_hits,
                "label": req.username,
            }
        )

    batch_id = compute_batch_id(req)
    report = aggregate_batch(
        batch_id=batch_id,
        username=req.username,
        filter_time_class=req.filter_time_class,
        depth=req.depth,
        cached_hits=cached_hits,
        items=results,
    )

    if req.use_gemini and settings.gemini_enabled:
        if on_progress:
            on_progress(
                {
                    "stage": "gemini",
                    "game_index": total,
                    "total_games": total,
                    "game_percent": 100,
                    "overall_percent": 94,
                    "cached_hits": cached_hits,
                    "label": req.username,
                }
            )
        enrich_batch_with_gemini(settings=settings, report=report)

    cache.put_batch_report(
        batch_id=report.batch_id,
        username=report.username,
        game_count=report.game_count,
        filter_time_class=report.filter_time_class,
        avg_accuracy=report.avg_accuracy,
        win_rate=report.win_rate,
        payload=report.model_dump_json(),
        created_at=report.created_at,
    )

    if on_progress:
        on_progress(
            {
                "stage": "done",
                "game_index": total,
                "total_games": total,
                "game_percent": 100,
                "overall_percent": 100,
                "cached_hits": cached_hits,
                "label": req.username,
            }
        )
    return report
