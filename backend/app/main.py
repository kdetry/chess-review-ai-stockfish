from __future__ import annotations

import asyncio
import json
import queue
import threading
import re
from datetime import datetime, timezone
from typing import AsyncGenerator

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, Response, StreamingResponse

from .batch_aggregator import hydrate_batch_game_points
from .batch_analyzer import run_batch_analysis
from .batch_report import render_batch_report_html
from .cache import ReviewCache, compute_game_id
from .chesscom import fetch_recent_games
from .config import get_settings, normalize_lang
from .engine import analyze_game
from .gemini_coach import explain_single_move_with_gemini
from .models import (
    AnalyzeRequest,
    BatchAnalyzeRequest,
    BatchPdfRequest,
    BatchReport,
    ChessComGameSummary,
    CoachExplainRequest,
    CoachExplainResponse,
    ConfigResponse,
    GameReview,
    PlayerReportRequest,
)
from .openings import OpeningBook
from .report_content import generate_player_report_content
from .report_pdf import render_html_to_pdf, render_report_html

settings = get_settings()
cache = ReviewCache(settings.cache_db_path)
opening_book = OpeningBook()

app = FastAPI(title="Chess Review Studio API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins + ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/api/config", response_model=ConfigResponse)
def get_config() -> ConfigResponse:
    s = get_settings()
    return ConfigResponse(
        default_lang=s.default_lang,  # type: ignore[arg-type]
        supported_langs=list(s.supported_langs),  # type: ignore[arg-type]
        stockfish_available=bool(s.stockfish_path),
        stockfish_path=s.stockfish_path or None,
        default_depth=s.default_depth,
        gemini_enabled=s.gemini_enabled,
        gemini_model=s.gemini_model,
        gemini_thinking_level=s.gemini_thinking_level,
    )


@app.get("/api/chesscom/{username}/games", response_model=list[ChessComGameSummary])
async def get_chesscom_games(
    username: str,
    limit: int = Query(default=20, ge=1, le=50),
) -> list[ChessComGameSummary]:
    try:
        return await fetch_recent_games(username, limit=limit)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502, detail=f"Failed to fetch games from Chess.com: {exc}"
        ) from exc


@app.get("/api/history")
def list_history(limit: int = Query(default=15, ge=1, le=50)) -> list[dict]:
    return cache.list_recent(limit=limit)


@app.get("/api/reviews/{game_id}", response_model=GameReview)
def get_review(game_id: str) -> GameReview:
    review = cache.get(game_id)
    if not review:
        raise HTTPException(status_code=404, detail="Review not found.")
    return review


@app.post("/api/analyze", response_model=GameReview)
async def analyze_endpoint(req: AnalyzeRequest) -> GameReview:
    s = get_settings()
    depth = req.depth or s.default_depth
    gid = compute_game_id(req.pgn, depth)
    if not req.force_refresh:
        cached = cache.get(gid)
        if cached and (not req.use_gemini or cached.gemini_used or not s.gemini_enabled):
            return cached

    try:
        review = await asyncio.to_thread(
            analyze_game,
            pgn_text=req.pgn,
            settings=s,
            depth=depth,
            use_gemini=req.use_gemini,
            source=req.source,
            game_url=req.game_url,
            opening_book=opening_book,
        )
        cache.put(review)
        return review
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Analysis failed: {exc}") from exc


@app.post("/api/analyze/stream")
async def analyze_stream_endpoint(req: AnalyzeRequest) -> StreamingResponse:
    s = get_settings()
    depth = req.depth or s.default_depth
    gid = compute_game_id(req.pgn, depth)

    async def event_gen() -> AsyncGenerator[str, None]:
        def sse(event: str, data: dict) -> str:
            return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

        if not req.force_refresh:
            cached = cache.get(gid)
            if cached and (not req.use_gemini or cached.gemini_used or not s.gemini_enabled):
                yield sse("progress", {"stage": "cached", "current": 1, "total": 1, "percent": 100})
                yield sse("complete", cached.model_dump())
                return

        q: queue.Queue[tuple[str, dict]] = queue.Queue()

        def worker() -> None:
            try:
                review = analyze_game(
                    pgn_text=req.pgn,
                    settings=s,
                    depth=depth,
                    use_gemini=req.use_gemini,
                    source=req.source,
                    game_url=req.game_url,
                    opening_book=opening_book,
                    on_progress=lambda p: q.put(("progress", p)),
                )
                cache.put(review)
                q.put(("complete", review.model_dump()))
            except Exception as exc:
                q.put(("error", {"detail": str(exc)}))

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()

        while True:
            try:
                evt, payload = q.get_nowait()
                yield sse(evt, payload)
                if evt in ("complete", "error"):
                    break
            except queue.Empty:
                if not thread.is_alive():
                    break
                await asyncio.sleep(0.12)

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/coach/explain", response_model=CoachExplainResponse)
async def coach_explain(req: CoachExplainRequest) -> CoachExplainResponse:
    s = get_settings()
    review = cache.get(req.game_id)
    if not review:
        raise HTTPException(status_code=404, detail="Review not found.")
    target = next((m for m in review.moves if m.ply == req.ply), None)
    if not target:
        raise HTTPException(status_code=404, detail="Move ply not found.")

    # Reuse Gemini answer only if no custom question was asked
    if not req.question and target.coach_source == "gemini":
        return CoachExplainResponse(
            ply=target.ply,
            explanation=target.explanation,
            source="gemini",
            model=review.gemini_model or s.gemini_model,
        )

    explanation, used_model, err = await asyncio.to_thread(
        explain_single_move_with_gemini,
        settings=s,
        metadata=review.metadata,
        move=target,
        question=req.question,
    )
    if explanation:
        final_model = used_model or s.gemini_model
        if not req.question:
            target.explanation = explanation
            target.coach_source = "gemini"
            review.gemini_used = True
            review.gemini_model = final_model
            cache.put(review)
        return CoachExplainResponse(
            ply=target.ply,
            explanation=explanation,
            source="gemini",
            model=final_model,
        )

    return CoachExplainResponse(
        ply=target.ply,
        explanation=target.explanation,
        source=target.coach_source,
        model=None,
        error=err,
    )


def _safe_filename(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "_", name.strip()).strip("_")
    return cleaned[:40] or "player"


@app.post("/api/report/pdf")
async def generate_report_pdf(req: PlayerReportRequest) -> Response:
    s = get_settings()
    review = cache.get(req.game_id)
    if not review:
        raise HTTPException(status_code=404, detail="Review not found.")

    lang = normalize_lang(req.lang or s.default_lang)
    player_name = review.metadata.white if req.side == "white" else review.metadata.black
    cache_key = f"{review.game_id}:{req.side}:{lang}"
    filename = f"chess-report-{_safe_filename(player_name)}-{req.side}-{lang}.pdf"

    if not req.force_refresh:
        cached = cache.get_report(cache_key)
        if cached:
            pdf_bytes, cached_name, _ = cached
            return Response(
                content=pdf_bytes,
                media_type="application/pdf",
                headers={
                    "Content-Disposition": f'attachment; filename="{cached_name}"',
                    "X-Report-Cache": "HIT",
                },
            )

    try:
        report_ai, phases, selected_moves, source_label = await asyncio.to_thread(
            generate_player_report_content,
            settings=s,
            review=review,
            side=req.side,
            lang=lang,  # type: ignore[arg-type]
        )
        html_doc = render_report_html(
            review=review,
            side=req.side,
            lang=lang,  # type: ignore[arg-type]
            report=report_ai,
            phases=phases,
            selected_moves=selected_moves,
            coach_source_label=source_label,
        )
        pdf_bytes = await asyncio.to_thread(render_html_to_pdf, html_doc)
        cache.put_report(
            cache_key,
            pdf_bytes,
            filename,
            html_doc,
            datetime.now(timezone.utc).isoformat(),
        )
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "X-Report-Cache": "MISS",
                "X-Coach-Source": source_label,
            },
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"PDF report failed: {exc}") from exc


@app.get("/api/report/html", response_class=HTMLResponse)
def get_report_html_preview(
    game_id: str,
    side: str = Query(..., pattern="^(white|black)$"),
    lang: str = Query(default="tr", pattern="^(tr|en)$"),
) -> HTMLResponse:
    cache_key = f"{game_id}:{side}:{lang}"
    cached = cache.get_report(cache_key)
    if not cached:
        raise HTTPException(status_code=404, detail="Report not generated yet.")
    return HTMLResponse(content=cached[2])


@app.post("/api/batch/analyze/stream")
async def batch_analyze_stream(req: BatchAnalyzeRequest) -> StreamingResponse:
    s = get_settings()

    async def event_gen() -> AsyncGenerator[str, None]:
        def sse(event: str, data: dict) -> str:
            return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

        q: queue.Queue[tuple[str, dict]] = queue.Queue()

        def worker() -> None:
            try:
                report = run_batch_analysis(
                    req=req,
                    settings=s,
                    cache=cache,
                    opening_book=opening_book,
                    on_progress=lambda p: q.put(("progress", p)),
                )
                q.put(("complete", report.model_dump()))
            except Exception as exc:
                q.put(("error", {"detail": str(exc)}))

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()

        while True:
            try:
                evt, payload = q.get_nowait()
                yield sse(evt, payload)
                if evt in ("complete", "error"):
                    break
            except queue.Empty:
                if not thread.is_alive():
                    break
                await asyncio.sleep(0.12)

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/api/batch/history")
def list_batch_history(limit: int = Query(default=15, ge=1, le=50)) -> list[dict]:
    return cache.list_batch_reports(limit=limit)


@app.get("/api/batch/{batch_id}", response_model=BatchReport)
def get_batch_report(batch_id: str) -> BatchReport:
    raw = cache.get_batch_report(batch_id)
    if not raw:
        raise HTTPException(status_code=404, detail="Batch report not found.")
    report = BatchReport.model_validate_json(raw)
    if hydrate_batch_game_points(report, cache):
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
    return report


@app.post("/api/batch/report/pdf")
async def generate_batch_pdf(req: BatchPdfRequest) -> Response:
    s = get_settings()
    raw = cache.get_batch_report(req.batch_id)
    if not raw:
        raise HTTPException(status_code=404, detail="Batch report not found.")
    report = BatchReport.model_validate_json(raw)
    if hydrate_batch_game_points(report, cache):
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
    lang = normalize_lang(req.lang or s.default_lang)
    # Include created_at and template version so re-analyzed reports never serve stale cached PDFs
    cache_key = f"{report.batch_id}:{lang}:v6:{report.created_at}"
    filename = f"chess-progress-{_safe_filename(report.username)}-{report.game_count}g-{lang}.pdf"

    if not req.force_refresh:
        cached = cache.get_batch_pdf(cache_key)
        if cached:
            pdf_bytes, cached_name, _ = cached
            return Response(
                content=pdf_bytes,
                media_type="application/pdf",
                headers={
                    "Content-Disposition": f'attachment; filename="{cached_name}"',
                    "X-Report-Cache": "HIT",
                },
            )

    try:
        html_doc = render_batch_report_html(report, lang)  # type: ignore[arg-type]
        pdf_bytes = await asyncio.to_thread(render_html_to_pdf, html_doc)
        cache.put_batch_pdf(
            cache_key,
            pdf_bytes,
            filename,
            html_doc,
            datetime.now(timezone.utc).isoformat(),
        )
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "X-Report-Cache": "MISS",
                "X-Coach-Source": report.coach_source,
            },
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Batch PDF failed: {exc}") from exc
