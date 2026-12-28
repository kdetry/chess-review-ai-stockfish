from __future__ import annotations

import re
import statistics
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Literal, Optional

import chess

from .models import (
    BatchCoachSummary,
    BatchGameInput,
    BatchGamePoint,
    BatchKeyMoment,
    BatchReport,
    BucketStat,
    ConversionStat,
    GameReview,
    LocalizedText,
    MoveAnalysis,
    OpeningAggregateStat,
    PhaseAggregateStat,
    Side,
    TacticProfileItem,
    TimeManagementStat,
)
from .report_content import _piece_count, compute_phase_stats
from .tactics import material_diff

MIN_PHASE_SAMPLE_MOVES = 50


def _resolve_user_side(review: GameReview, inp: BatchGameInput, username: str) -> Side:
    uname = username.strip().lower()
    if review.metadata.white.strip().lower() == uname:
        return "white"
    if review.metadata.black.strip().lower() == uname:
        return "black"
    return inp.user_color


def _resolve_outcome(review: GameReview, side: Side, inp: BatchGameInput) -> Literal["win", "loss", "draw"]:
    res = review.metadata.result.strip()
    if res == "1-0":
        return "win" if side == "white" else "loss"
    if res == "0-1":
        return "win" if side == "black" else "loss"
    if res == "1/2-1/2":
        return "draw"
    return inp.user_outcome


def _parse_clock_seconds(clk: Optional[str]) -> Optional[float]:
    if not clk:
        return None
    parts = clk.strip().split(":")
    try:
        if len(parts) == 3:
            return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
        if len(parts) == 2:
            return int(parts[0]) * 60 + float(parts[1])
        return float(parts[0])
    except Exception:
        return None


def _parse_time_control(tc: Optional[str]) -> tuple[Optional[float], float]:
    """Parse PGN TimeControl like '600', '180+2', '60+1' -> (base_seconds, increment_seconds)."""
    if not tc:
        return None, 0.0
    m = re.match(r"^\s*(\d+)(?:\+(\d+))?\s*$", tc.strip())
    if not m:
        return None, 0.0
    return float(m.group(1)), float(m.group(2) or 0)


def _dynamic_thresholds(base_sec: Optional[float], time_class: str) -> tuple[float, float]:
    """Return (low_time_threshold_sec, impulsive_threshold_sec) adapted to game speed."""
    if base_sec is None:
        if time_class == "bullet":
            return 15.0, 1.5
        if time_class == "blitz":
            return 45.0, 3.0
        return 120.0, 5.0
    low_thr = min(120.0, max(10.0, base_sec * 0.20))
    if base_sec <= 120:
        imp_thr = 1.5
    elif base_sec <= 300:
        imp_thr = 3.0
    else:
        imp_thr = 5.0
    return low_thr, imp_thr


def _move_phase(mv: MoveAnalysis) -> str:
    if mv.classification == "book" or mv.move_number <= 10:
        return "opening"
    if _piece_count(mv.fen_before) <= 10:
        return "endgame"
    return "middlegame"


def _classify_termination(term: str, outcome: str) -> str:
    low = (term or "").lower()
    if "checkmate" in low or "mat" in low:
        return "checkmate"
    if "resign" in low or "terk" in low or "abandon" in low:
        return "resignation"
    if "time" in low or "süre" in low:
        return "timeout"
    if outcome == "draw" or any(k in low for k in ("drawn", "draw", "stalemate", "repetition", "insufficient", "agreement", "50-move")):
        return "draw"
    return "other"


def _extract_final_game_metrics(review: GameReview, side: Side) -> tuple[int, Optional[int], Optional[int], Optional[int]]:
    """Return (move_count, final_material_diff, final_eval_cp, final_mate) from user's perspective."""
    if not review.moves:
        return 0, None, None, None
    last = review.moves[-1]
    move_count = last.move_number
    try:
        board = chess.Board(last.fen_after)
        color = chess.WHITE if side == "white" else chess.BLACK
        mat_diff = material_diff(board, color)
    except Exception:
        mat_diff = None
    sign = 1 if side == "white" else -1
    f_cp = (last.eval_after_cp * sign) if last.eval_after_cp is not None else None
    f_mate = (last.mate_after * sign) if last.mate_after is not None else None
    return move_count, mat_diff, f_cp, f_mate


def hydrate_batch_game_points(report: BatchReport, cache) -> bool:
    """Backfill move_count & final_material_diff for older cached batch reports from reviews cache."""
    updated = False
    for gp in report.game_points:
        if gp.move_count > 0 and gp.final_material_diff is not None:
            continue
        rev = cache.get(gp.game_id)
        if rev is None:
            continue
        mc, mat_diff, f_cp, f_mate = _extract_final_game_metrics(rev, gp.color)
        if gp.move_count == 0 and mc > 0:
            gp.move_count = mc
            updated = True
        if gp.final_material_diff is None and mat_diff is not None:
            gp.final_material_diff = mat_diff
            updated = True
        if gp.final_eval_cp is None and f_cp is not None:
            gp.final_eval_cp = f_cp
            updated = True
        if gp.final_mate is None and f_mate is not None:
            gp.final_mate = f_mate
            updated = True
    return updated


def _eval_for_side_cp(cp_white: Optional[int], mate_white: Optional[int], side: Side) -> float:
    if mate_white is not None:
        val = 1000.0 if mate_white > 0 else -1000.0
    else:
        val = float(cp_white or 0)
    return val if side == "white" else -val


def _bucket_stats(points: list[BatchGamePoint], key_fn) -> list[BucketStat]:
    groups: dict[str, list[BatchGamePoint]] = defaultdict(list)
    for p in points:
        groups[key_fn(p)].append(p)
    out: list[BucketStat] = []
    for key, items in groups.items():
        n = len(items)
        wins = sum(1 for x in items if x.outcome == "win")
        draws = sum(1 for x in items if x.outcome == "draw")
        losses = sum(1 for x in items if x.outcome == "loss")
        out.append(
            BucketStat(
                key=key,
                games=n,
                wins=wins,
                draws=draws,
                losses=losses,
                win_rate=round((wins + 0.5 * draws) / n * 100.0, 1),
                avg_accuracy=round(sum(x.accuracy for x in items) / n, 1),
                avg_blunders=round(sum(x.blunders for x in items) / n, 2),
            )
        )
    out.sort(key=lambda b: (-b.games, b.key))
    return out


def _build_rule_batch_coach(
    *,
    username: str,
    game_count: int,
    avg_accuracy: float,
    median_accuracy: float,
    accuracy_delta: float,
    win_rate: float,
    total_blunders: int,
    total_mistakes: int,
    total_missed_mates: int,
    by_phase: list[PhaseAggregateStat],
    openings_best: list[OpeningAggregateStat],
    openings_worst: list[OpeningAggregateStat],
    tactic_profile: list[TacticProfileItem],
    time_mgmt: TimeManagementStat,
    conversion: ConversionStat,
) -> BatchCoachSummary:
    delta_tr = (
        f"İlk yarıya göre +{accuracy_delta:.1f}% gelişim görünüyor."
        if accuracy_delta >= 1.0
        else f"İlk yarıya göre {accuracy_delta:.1f}% dalgalanma var."
        if accuracy_delta <= -1.0
        else "Doğruluk çizgin maçlar boyunca dengeli seyrediyor."
    )
    delta_en = (
        f"You improved by +{accuracy_delta:.1f}% compared to the first half of the batch."
        if accuracy_delta >= 1.0
        else f"Accuracy dipped by {accuracy_delta:.1f}% compared to the first half."
        if accuracy_delta <= -1.0
        else "Your accuracy stayed steady across this batch."
    )

    # Prefer phases with reliable sample size (>= MIN_PHASE_SAMPLE_MOVES)
    reliable_phases = [p for p in by_phase if p.total_moves > 0 and not p.low_sample]
    phase_pool = reliable_phases if reliable_phases else [p for p in by_phase if p.total_moves >= 10]
    best_phase = max(phase_pool, key=lambda p: p.avg_accuracy, default=None)
    worst_phase = min(phase_pool, key=lambda p: p.avg_accuracy, default=None)

    phase_tr = {"opening": "Açılış", "middlegame": "Orta Oyun", "endgame": "Oyun Sonu"}
    phase_en = {"opening": "Opening", "middlegame": "Middlegame", "endgame": "Endgame"}

    top_tactic = tactic_profile[0] if tactic_profile else None
    tactic_tr = {
        "hangs_moved_piece": "taşını korumasız bırakma",
        "hangs_other_piece": "başka bir taşı savunmasız bırakma",
        "allows_fork": "rakip çatalına düşme",
        "missed_fork": "çatal fırsatı kaçırma",
        "missed_free_piece": "boşta taş kaçırma",
        "loses_material": "taktik materyal kaybı",
        "missed_mate": "zorunlu mat kaçırma",
        "allows_mate": "rakibe zorunlu mat verme",
    }
    tactic_en = {
        "hangs_moved_piece": "leaving moved pieces hanging",
        "hangs_other_piece": "leaving another piece undefended",
        "allows_fork": "walking into forks",
        "missed_fork": "missing fork tactics",
        "missed_free_piece": "missing free pieces",
        "loses_material": "losing material tactically",
        "missed_mate": "missing forced mates",
        "allows_mate": "allowing forced mates",
    }

    strengths_tr: list[str] = [
        f"{game_count} maçta ortalama %{avg_accuracy:.1f} (medyan %{median_accuracy:.1f}) doğruluk ve %{win_rate:.1f} puan oranı yakaladın."
    ]
    strengths_en: list[str] = [
        f"Averaged {avg_accuracy:.1f}% (median {median_accuracy:.1f}%) accuracy with a {win_rate:.1f}% score rate across {game_count} games."
    ]
    if best_phase:
        strengths_tr.append(
            f"En güçlü oyun fazın {phase_tr[best_phase.phase]} (%{best_phase.avg_accuracy:.1f} doğruluk, {best_phase.total_moves} hamle)."
        )
        strengths_en.append(
            f"Strongest phase is the {phase_en[best_phase.phase]} ({best_phase.avg_accuracy:.1f}% accuracy over {best_phase.total_moves} moves)."
        )
    if conversion.conversion_rate is not None and conversion.winning_positions_reached >= 2:
        strengths_tr.append(
            f"+3.0 üstünlük yakaladığın {conversion.winning_positions_reached} maçın {conversion.converted_wins}'ini kazandın (%{conversion.conversion_rate:.0f} dönüştürme)."
        )
        strengths_en.append(
            f"Converted {conversion.converted_wins} of {conversion.winning_positions_reached} winning (+3.0) positions ({conversion.conversion_rate:.0f}%)."
        )
    elif openings_best:
        ob = openings_best[0]
        side_tr = "Beyaz" if ob.side == "white" else "Siyah"
        side_en = "White" if ob.side == "white" else "Black"
        strengths_tr.append(
            f"En verimli açılışın {side_tr} ile {ob.name} ({ob.games} maç, %{ob.win_rate:.0f} puan)."
        )
        strengths_en.append(
            f"Best-performing opening is {ob.name} as {side_en} ({ob.games} games, {ob.win_rate:.0f}% score)."
        )

    habits_tr: list[str] = []
    habits_en: list[str] = []
    if total_blunders > 0:
        first_b_tr = (
            f" İlk kritik hata ortalama {conversion.avg_first_blunder_move:.1f}. hamlede geliyor."
            if conversion.avg_first_blunder_move
            else ""
        )
        first_b_en = (
            f" First blunder averages move {conversion.avg_first_blunder_move:.1f}."
            if conversion.avg_first_blunder_move
            else ""
        )
        habits_tr.append(
            f"Maç başına ortalama {total_blunders / max(1, game_count):.1f} kritik hata (toplam {total_blunders}) ve {total_mistakes} basit hata yapılıyor.{first_b_tr}"
        )
        habits_en.append(
            f"Averaging {total_blunders / max(1, game_count):.1f} blunders per game ({total_blunders} total) plus {total_mistakes} mistakes.{first_b_en}"
        )
    if time_mgmt.games_with_clock > 0 and (time_mgmt.impulsive_blunders > 0 or time_mgmt.blunders_in_time_trouble > 0):
        habits_tr.append(
            f"Saat verisine göre kritik hataların %{time_mgmt.blunder_time_trouble_pct:.0f}'i zaman sıkışmasında; {time_mgmt.impulsive_blunders} kritik hata acele/dürtüsel hamleden geldi."
        )
        habits_en.append(
            f"Clock data shows {time_mgmt.blunder_time_trouble_pct:.0f}% of blunders happened in time trouble, with {time_mgmt.impulsive_blunders} impulsive blunders."
        )
    if total_missed_mates > 0:
        habits_tr.append(f"Toplam {total_missed_mates} kez zorunlu mat şansı kaçırıldı.")
        habits_en.append(f"Missed {total_missed_mates} forced checkmate sequence(s) in total.")
    if top_tactic:
        habits_tr.append(
            f"En sık tekrarlanan hata kalıbı: {tactic_tr.get(top_tactic.tag, top_tactic.tag)} ({top_tactic.count} kez)."
        )
        habits_en.append(
            f"Most frequent tactical issue: {tactic_en.get(top_tactic.tag, top_tactic.tag)} ({top_tactic.count} times)."
        )
    if not habits_tr:
        habits_tr.append("Kritik zafiyet az; küçük doğruluk kayıplarını azaltmaya odaklan.")
        habits_en.append("Few major weaknesses; focus on trimming minor inaccuracies.")

    worst_opening_name = openings_worst[0].name if openings_worst else None
    plan_tr = [
        (
            f"Hafta 1 — Tempo & Hata Önleme: Özellikle ilk kritik hata eşiğin olan {conversion.avg_first_blunder_move:.0f}. hamle civarında 'Şah, Alış, Tehdit' kontrolü için 3–5 sn ayır."
            if conversion.avg_first_blunder_move
            else f"Hafta 1 — Hata Önleme: Her hamle öncesi 3 saniye 'Şah, Alış, Tehdit' kontrolü yap ve {total_blunders} kritik hatanın yarısını elemeni hedefle."
        ),
        "Hafta 2 — Taktik Keskinlik: Günde 15 dakika çatal, açmaz ve boşta taş bulmacaları çöz" + (" (özellikle mat-1/2/3 temaları)." if total_missed_mates > 0 else "."),
        (
            f"Hafta 3 — Açılış Disiplini: Zorlandığın '{worst_opening_name}' varyantında ilk 8 hamlelik güvenilir bir plan oluştur."
            if worst_opening_name
            else "Hafta 3 — Açılış Disiplini: En sık oynadığın iki açılışta ilk 8 hamlelik temel planları pekiştir."
        ),
        (
            f"Hafta 4 — Faz Odaklı Çalışma: {phase_tr[worst_phase.phase]} fazında oynadığın en zayıf 5 maçı tekrar çözüp gelişimini yeni bir toplu raporla ölç."
            if worst_phase
            else "Hafta 4 — Oyun Tekrarı: Son 5 kaybını tekrar çözüp gelişimini yeni bir toplu raporla karşılaştır."
        ),
    ]
    plan_en = [
        (
            f"Week 1 — Pacing & Blunder Check: Around move {conversion.avg_first_blunder_move:.0f} (your average first blunder), pause 3–5s for 'Checks, Captures, Threats'."
            if conversion.avg_first_blunder_move
            else f"Week 1 — Blunder Check: Run a 3-second 'Checks, Captures, Threats' scan every move to cut your {total_blunders} blunders in half."
        ),
        "Week 2 — Tactical Vision: Solve 15 minutes of daily puzzles on forks, pins, and hanging pieces" + (" (plus M#1–M#3 mating nets)." if total_missed_mates > 0 else "."),
        (
            f"Week 3 — Opening Stability: Prepare a simple, solid 8-move setup against '{worst_opening_name}'."
            if worst_opening_name
            else "Week 3 — Opening Stability: Consolidate reliable 8-move plans in your two main openings."
        ),
        (
            f"Week 4 — Phase Focus: Review your 5 toughest {phase_en[worst_phase.phase]} positions, then re-benchmark with a new batch report."
            if worst_phase
            else "Week 4 — Re-Benchmark: Replay your 5 toughest losses and measure progress with a new batch report."
        ),
    ]

    return BatchCoachSummary(
        headline=LocalizedText(
            tr=f"{username} — {game_count} Maçlık Gelişim Raporu",
            en=f"{username} — {game_count}-Game Progress Report",
        ),
        executive_summary=LocalizedText(
            tr=f"{game_count} maçlık analizde ortalama %{avg_accuracy:.1f} (medyan %{median_accuracy:.1f}) doğruluk ve %{win_rate:.1f} puan oranı elde ettin. {delta_tr}",
            en=f"Across {game_count} analyzed games, you averaged {avg_accuracy:.1f}% (median {median_accuracy:.1f}%) accuracy with a {win_rate:.1f}% score rate. {delta_en}",
        ),
        strengths={"tr": strengths_tr[:3], "en": strengths_en[:3]},
        habits_to_fix={"tr": habits_tr[:3], "en": habits_en[:3]},
        study_plan={"tr": plan_tr, "en": plan_en},
    )


def aggregate_batch(
    *,
    batch_id: str,
    username: str,
    filter_time_class: str,
    depth: int,
    cached_hits: int,
    items: list[tuple[BatchGameInput, GameReview]],
) -> BatchReport:
    ordered = sorted(items, key=lambda pair: pair[0].end_time or 0)

    game_points: list[BatchGamePoint] = []
    phase_buckets: dict[str, list[tuple[float, int, int, int, int]]] = {
        "opening": [],
        "middlegame": [],
        "endgame": [],
    }
    tactic_counter: Counter[str] = Counter()
    missed_mate_breakdown: Counter[str] = Counter()
    opening_groups: dict[tuple[Side, str], list[tuple[BatchGamePoint, str | None]]] = defaultdict(list)

    # New metrics accumulators
    games_with_clock = 0
    total_blunders_with_clock = 0
    blunders_in_time_trouble = 0
    impulsive_blunders = 0
    impulsive_mistakes = 0
    move_times_all: list[float] = []
    low_thr_samples: list[float] = []
    imp_thr_samples: list[float] = []

    winning_reached = 0
    converted_wins = 0
    losing_faced = 0
    saved_games = 0
    first_blunder_moves: list[int] = []
    term_counter: Counter[str] = Counter()

    moment_candidates: list[tuple[tuple, BatchKeyMoment]] = []

    total_brilliants = total_greats = total_inacc = total_mistakes = total_misses = total_blunders = total_missed_mates = 0

    for idx, (inp, review) in enumerate(ordered, start=1):
        side = _resolve_user_side(review, inp, username)
        outcome = _resolve_outcome(review, side, inp)
        summary = review.summary_white if side == "white" else review.summary_black
        counts = summary.counts
        opp = review.metadata.black if side == "white" else review.metadata.white
        user_elo = review.metadata.white_elo if side == "white" else review.metadata.black_elo
        opp_elo = review.metadata.black_elo if side == "white" else review.metadata.white_elo
        if not user_elo:
            user_elo = inp.user_rating
        if not opp_elo:
            opp_elo = inp.opponent_rating

        term_counter[_classify_termination(review.metadata.termination, outcome)] += 1

        # Parse time control & dynamic thresholds for this game
        base_sec, inc_sec = _parse_time_control(review.metadata.time_control)
        low_thr, imp_thr = _dynamic_thresholds(base_sec, inp.time_class)
        prev_user_clk: Optional[float] = base_sec
        game_has_clock = False
        move_time_map: dict[int, float] = {}

        # Track conversion (+3.0 for >=2 consecutive user moves), resilience (-3.0 for >=2 consecutive), & first blunder
        win_streak = 0
        lose_streak = 0
        reached_win = False
        faced_loss = False
        first_blunder_mn: Optional[int] = None

        for mv in review.moves:
            if mv.side != side:
                continue
            # Clock analysis
            curr_clk = _parse_clock_seconds(mv.clock)
            if curr_clk is not None:
                game_has_clock = True
                if prev_user_clk is not None:
                    spent = max(0.0, prev_user_clk - curr_clk + inc_sec)
                    # Guard against extreme clock glitches
                    if spent <= 1800.0:
                        move_time_map[mv.ply] = round(spent, 1)
                        move_times_all.append(spent)
                        if mv.classification == "blunder" and spent < imp_thr:
                            impulsive_blunders += 1
                        elif mv.classification in ("mistake", "miss") and spent < imp_thr:
                            impulsive_mistakes += 1
                if mv.classification == "blunder":
                    total_blunders_with_clock += 1
                    if curr_clk < low_thr:
                        blunders_in_time_trouble += 1
                prev_user_clk = curr_clk

            if mv.classification == "blunder" and first_blunder_mn is None:
                first_blunder_mn = mv.move_number

            eval_after_me = _eval_for_side_cp(mv.eval_after_cp, mv.mate_after, side)
            if eval_after_me >= 300.0:
                win_streak += 1
                if win_streak >= 2:
                    reached_win = True
            else:
                win_streak = 0

            if eval_after_me <= -300.0:
                lose_streak += 1
                if lose_streak >= 2:
                    faced_loss = True
            else:
                lose_streak = 0

        if game_has_clock:
            games_with_clock += 1
            low_thr_samples.append(low_thr)
            imp_thr_samples.append(imp_thr)

        if reached_win:
            winning_reached += 1
            if outcome == "win":
                converted_wins += 1
        if faced_loss:
            losing_faced += 1
            if outcome in ("win", "draw"):
                saved_games += 1
        if first_blunder_mn is not None:
            first_blunder_moves.append(first_blunder_mn)

        mm_list = summary.missed_mates or []
        for mm in mm_list:
            bucket = f"M#{mm.mate_in}" if mm.mate_in <= 4 else "M#5+"
            missed_mate_breakdown[bucket] += 1

        move_count, final_mat_diff, final_eval_cp, final_mate = _extract_final_game_metrics(review, side)

        gp = BatchGamePoint(
            index=idx,
            game_id=review.game_id,
            date=review.metadata.date or (datetime.fromtimestamp(inp.end_time).strftime("%Y.%m.%d") if inp.end_time else ""),
            end_time=inp.end_time,
            opponent=opp or inp.opponent or "Opponent",
            color=side,
            outcome=outcome,
            time_class=inp.time_class or "standard",
            user_rating=user_elo,
            opponent_rating=opp_elo,
            accuracy=summary.accuracy,
            estimated_elo=summary.estimated_elo,
            avg_cp_loss=summary.avg_cp_loss,
            opening_eco=review.metadata.opening_eco,
            opening_name=review.metadata.opening_name,
            move_count=move_count,
            final_material_diff=final_mat_diff,
            final_eval_cp=final_eval_cp,
            final_mate=final_mate,
            brilliants=counts.get("brilliant", 0),
            greats=counts.get("great", 0),
            inaccuracies=counts.get("inaccuracy", 0),
            mistakes=counts.get("mistake", 0),
            misses=counts.get("miss", 0),
            blunders=counts.get("blunder", 0),
            missed_mates=len(mm_list),
        )
        game_points.append(gp)

        total_brilliants += gp.brilliants
        total_greats += gp.greats
        total_inacc += gp.inaccuracies
        total_mistakes += gp.mistakes
        total_misses += gp.misses
        total_blunders += gp.blunders
        total_missed_mates += gp.missed_mates

        if review.metadata.opening_name:
            op_key = review.metadata.opening_name.split(":")[0].strip()
            opening_groups[(side, op_key)].append((gp, review.metadata.opening_eco))

        for ps in compute_phase_stats(review.moves, side):
            if ps.move_count > 0:
                phase_buckets[ps.phase].append(
                    (ps.accuracy * ps.move_count, ps.move_count, ps.mistakes, ps.blunders, ps.brilliants)
                )

        mm_map = {mm.ply: mm.mate_in for mm in mm_list}
        for mv in review.moves:
            if mv.side != side:
                continue
            for tf in mv.tactics:
                if tf.tag in (
                    "hangs_moved_piece",
                    "hangs_other_piece",
                    "allows_fork",
                    "missed_fork",
                    "missed_free_piece",
                    "loses_material",
                    "missed_mate",
                    "allows_mate",
                ):
                    tactic_counter[tf.tag] += 1

            is_mm = mv.ply in mm_map
            win_after_me = mv.win_pct_after_white if side == "white" else 100.0 - mv.win_pct_after_white

            # Sharp Win%-loss weighted selection so decisive swings beat garbage-time moves!
            prio: Optional[int] = None
            if mv.classification in ("blunder", "miss") and mv.win_pct_loss >= 20.0:
                prio = 0
            elif is_mm and (mv.win_pct_loss >= 15.0 or win_after_me <= 85.0):
                prio = 0
            elif mv.classification == "brilliant":
                prio = 1
            elif mv.classification in ("mistake", "miss") and mv.win_pct_loss >= 12.0:
                prio = 2
            elif is_mm:
                prio = 3
            elif mv.classification == "great" and 15.0 <= win_after_me <= 88.0:
                prio = 4
            elif mv.classification in ("blunder", "mistake"):
                prio = 5

            if prio is not None:
                moment_candidates.append(
                    (
                        (prio, -mv.win_pct_loss, mv.ply),
                        BatchKeyMoment(
                            game_id=review.game_id,
                            ply=mv.ply,
                            move_number=mv.move_number,
                            side=mv.side,
                            opponent=gp.opponent,
                            date=gp.date,
                            san=mv.san,
                            classification=mv.classification,
                            fen_before=mv.fen_before,
                            from_square=mv.from_square,
                            to_square=mv.to_square,
                            best_move_uci=mv.best_move_uci,
                            best_move_san=mv.best_move_san,
                            best_move_from=mv.best_move_from,
                            best_move_to=mv.best_move_to,
                            pv_best_san=mv.pv_best_san[:5],
                            pv_after_san=mv.pv_after_san[:4],
                            pv_after_uci=mv.pv_after_uci[:3],
                            eval_before_cp=mv.eval_before_cp,
                            mate_before=mv.mate_before,
                            eval_after_cp=mv.eval_after_cp,
                            mate_after=mv.mate_after,
                            win_pct_loss=mv.win_pct_loss,
                            missed_mate_in=mm_map.get(mv.ply),
                            clock=mv.clock,
                            move_time_sec=move_time_map.get(mv.ply),
                            phase=_move_phase(mv),
                            explanation=mv.explanation,
                        ),
                    )
                )

    n = len(game_points)
    wins = sum(1 for g in game_points if g.outcome == "win")
    draws = sum(1 for g in game_points if g.outcome == "draw")
    losses = sum(1 for g in game_points if g.outcome == "loss")
    win_rate = round((wins + 0.5 * draws) / n * 100.0, 1) if n else 0.0
    avg_accuracy = round(sum(g.accuracy for g in game_points) / n, 1) if n else 0.0
    median_accuracy = round(float(statistics.median([g.accuracy for g in game_points])), 1) if n else 0.0
    avg_est_elo = int(round(sum(g.estimated_elo for g in game_points) / n, -1)) if n else 0
    avg_cp_loss = round(sum(g.avg_cp_loss for g in game_points) / n, 1) if n else 0.0

    if n >= 2:
        half = n // 2
        first_avg = sum(g.accuracy for g in game_points[:half]) / half
        second_avg = sum(g.accuracy for g in game_points[half:]) / (n - half)
        accuracy_delta = round(second_avg - first_avg, 1)
    else:
        accuracy_delta = 0.0

    by_color = _bucket_stats(game_points, lambda g: g.color)
    by_time_class = _bucket_stats(game_points, lambda g: g.time_class)

    by_phase: list[PhaseAggregateStat] = []
    for phase in ("opening", "middlegame", "endgame"):
        rows = phase_buckets[phase]
        total_mv = sum(r[1] for r in rows)
        if total_mv == 0:
            by_phase.append(
                PhaseAggregateStat(phase=phase, total_moves=0, avg_accuracy=0.0, mistakes=0, blunders=0, brilliants=0, low_sample=True)
            )
        else:
            by_phase.append(
                PhaseAggregateStat(
                    phase=phase,
                    total_moves=total_mv,
                    avg_accuracy=round(sum(r[0] for r in rows) / total_mv, 1),
                    mistakes=sum(r[2] for r in rows),
                    blunders=sum(r[3] for r in rows),
                    brilliants=sum(r[4] for r in rows),
                    low_sample=total_mv < MIN_PHASE_SAMPLE_MOVES,
                )
            )

    all_openings: list[OpeningAggregateStat] = []
    for (op_side, name), pairs in opening_groups.items():
        gn = len(pairs)
        ow = sum(1 for gp, _ in pairs if gp.outcome == "win")
        od = sum(1 for gp, _ in pairs if gp.outcome == "draw")
        ol = sum(1 for gp, _ in pairs if gp.outcome == "loss")
        eco = next((e for _, e in pairs if e), None)
        all_openings.append(
            OpeningAggregateStat(
                name=name,
                eco=eco,
                side=op_side,
                games=gn,
                wins=ow,
                draws=od,
                losses=ol,
                win_rate=round((ow + 0.5 * od) / gn * 100.0, 1),
                avg_accuracy=round(sum(gp.accuracy for gp, _ in pairs) / gn, 1),
                avg_blunders=round(sum(gp.blunders for gp, _ in pairs) / gn, 2),
            )
        )
    all_openings.sort(key=lambda o: (-o.games, -o.avg_accuracy, o.name))

    frequent = [o for o in all_openings if o.games >= 2]
    pool = frequent if len(frequent) >= 2 else all_openings
    openings_best = sorted(pool, key=lambda o: (-o.win_rate, -o.avg_accuracy))[:3]
    openings_worst = sorted(pool, key=lambda o: (o.win_rate, o.avg_accuracy))[:3]
    if len(pool) <= 1:
        openings_worst = []

    tactic_profile = [
        TacticProfileItem(tag=tag, count=cnt)
        for tag, cnt in tactic_counter.most_common(8)
    ]

    time_mgmt = TimeManagementStat(
        games_with_clock=games_with_clock,
        total_blunders_with_clock=total_blunders_with_clock,
        blunders_in_time_trouble=blunders_in_time_trouble,
        blunder_time_trouble_pct=(
            round(blunders_in_time_trouble / total_blunders_with_clock * 100.0, 1)
            if total_blunders_with_clock > 0
            else 0.0
        ),
        impulsive_blunders=impulsive_blunders,
        impulsive_mistakes=impulsive_mistakes,
        avg_move_time_sec=round(sum(move_times_all) / len(move_times_all), 1) if move_times_all else None,
        low_time_threshold_sec=round(statistics.median(low_thr_samples), 0) if low_thr_samples else 120.0,
        impulsive_threshold_sec=round(statistics.median(imp_thr_samples), 1) if imp_thr_samples else 5.0,
    )

    conversion = ConversionStat(
        winning_positions_reached=winning_reached,
        converted_wins=converted_wins,
        conversion_rate=round(converted_wins / winning_reached * 100.0, 1) if winning_reached > 0 else None,
        losing_positions_faced=losing_faced,
        saved_games=saved_games,
        resilience_rate=round(saved_games / losing_faced * 100.0, 1) if losing_faced > 0 else None,
        avg_first_blunder_move=(
            round(sum(first_blunder_moves) / len(first_blunder_moves), 1) if first_blunder_moves else None
        ),
        first_blunder_games=len(first_blunder_moves),
        termination_breakdown=dict(term_counter.most_common()),
    )

    moment_candidates.sort(key=lambda x: x[0])
    per_game_cap: Counter[str] = Counter()
    selected_moments: list[BatchKeyMoment] = []
    for _, bm in moment_candidates:
        if len(selected_moments) >= 8:
            break
        if per_game_cap[bm.game_id] >= 2 and n >= 4:
            continue
        selected_moments.append(bm)
        per_game_cap[bm.game_id] += 1

    coach = _build_rule_batch_coach(
        username=username,
        game_count=n,
        avg_accuracy=avg_accuracy,
        median_accuracy=median_accuracy,
        accuracy_delta=accuracy_delta,
        win_rate=win_rate,
        total_blunders=total_blunders,
        total_mistakes=total_mistakes + total_misses,
        total_missed_mates=total_missed_mates,
        by_phase=by_phase,
        openings_best=openings_best,
        openings_worst=openings_worst,
        tactic_profile=tactic_profile,
        time_mgmt=time_mgmt,
        conversion=conversion,
    )

    return BatchReport(
        batch_id=batch_id,
        username=username,
        game_count=n,
        depth=depth,
        filter_time_class=filter_time_class,
        cached_hits=cached_hits,
        wins=wins,
        draws=draws,
        losses=losses,
        win_rate=win_rate,
        avg_accuracy=avg_accuracy,
        median_accuracy=median_accuracy,
        accuracy_delta=accuracy_delta,
        avg_estimated_elo=avg_est_elo,
        avg_cp_loss=avg_cp_loss,
        total_brilliants=total_brilliants,
        total_greats=total_greats,
        total_inaccuracies=total_inacc,
        total_mistakes=total_mistakes,
        total_misses=total_misses,
        total_blunders=total_blunders,
        total_missed_mates=total_missed_mates,
        missed_mate_breakdown=dict(sorted(missed_mate_breakdown.items())),
        game_points=game_points,
        by_color=by_color,
        by_time_class=by_time_class,
        by_phase=by_phase,
        openings_best=openings_best,
        openings_worst=openings_worst,
        all_openings=all_openings[:12],
        tactic_profile=tactic_profile,
        time_management=time_mgmt,
        conversion=conversion,
        key_moments=selected_moments,
        coach=coach,
        coach_source="rule",
        gemini_used=False,
        gemini_model=None,
        created_at=datetime.now(timezone.utc).isoformat(),
    )
