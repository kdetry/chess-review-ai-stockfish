from __future__ import annotations

import json
import logging
from typing import Optional

import chess
from pydantic import BaseModel, Field

from .config import Settings
from .gemini_coach import _call_interactions
from .models import GameReview, Lang, MoveAnalysis, Side

logger = logging.getLogger(__name__)


class PhaseStat(BaseModel):
    phase: str  # opening | middlegame | endgame
    move_count: int
    accuracy: float
    mistakes: int
    blunders: int
    brilliants: int


class ReportMoveNote(BaseModel):
    ply: int
    title: str = Field(description="Short 3-6 word headline for this moment.")
    why: str = Field(description="Clear 2-3 sentence explanation strictly grounded in Stockfish data.")
    lesson: str = Field(description="One practical actionable takeaway sentence.")


class PlayerReportAI(BaseModel):
    headline: str = Field(description="Short motivating coaching report title.")
    executive_summary: str = Field(description="3-4 sentence personalized summary of the player's performance.")
    strengths: list[str] = Field(description="3 concise specific strengths grounded in the game data.")
    weaknesses: list[str] = Field(description="3 concise specific weaknesses/patterns grounded in the game data.")
    move_notes: list[ReportMoveNote] = Field(default_factory=list)
    action_plan: list[str] = Field(description="4 concrete, practical training steps tailored to this player.")


def _piece_count(fen: str) -> int:
    board_part = fen.split(" ")[0]
    return sum(1 for c in board_part if c.isalpha() and c.lower() != "k")


def compute_phase_stats(moves: list[MoveAnalysis], side: Side) -> list[PhaseStat]:
    buckets: dict[str, list[MoveAnalysis]] = {
        "opening": [],
        "middlegame": [],
        "endgame": [],
    }
    for m in moves:
        if m.side != side:
            continue
        non_king = _piece_count(m.fen_before)
        if m.classification == "book" or m.move_number <= 10:
            buckets["opening"].append(m)
        elif non_king <= 10:
            buckets["endgame"].append(m)
        else:
            buckets["middlegame"].append(m)

    result: list[PhaseStat] = []
    for phase in ("opening", "middlegame", "endgame"):
        items = buckets[phase]
        if not items:
            result.append(
                PhaseStat(phase=phase, move_count=0, accuracy=0.0, mistakes=0, blunders=0, brilliants=0)
            )
            continue
        acc = sum(m.accuracy for m in items) / len(items)
        result.append(
            PhaseStat(
                phase=phase,
                move_count=len(items),
                accuracy=round(acc, 1),
                mistakes=sum(1 for m in items if m.classification in ("mistake", "miss")),
                blunders=sum(1 for m in items if m.classification == "blunder"),
                brilliants=sum(1 for m in items if m.classification in ("brilliant", "great")),
            )
        )
    return result


def select_player_key_moves(review: GameReview, side: Side, max_moves: int = 8) -> list[MoveAnalysis]:
    player_moves = [m for m in review.moves if m.side == side]
    missed_mate_plies = {
        mm.ply
        for mm in (
            review.summary_white.missed_mates
            if side == "white"
            else review.summary_black.missed_mates
        )
    }
    priority = {
        "brilliant": 0,
        "blunder": 1,
        "miss": 2,
        "great": 3,
        "mistake": 4,
        "inaccuracy": 5,
    }
    candidates = [
        m for m in player_moves if m.classification in priority or m.ply in missed_mate_plies
    ]
    candidates.sort(
        key=lambda m: (
            -1 if m.ply in missed_mate_plies else priority.get(m.classification, 6),
            -m.win_pct_loss,
            m.ply,
        )
    )
    selected = candidates[:max_moves]
    # If very clean game with few notable moves, add top 2 best moves so the report still has diagrams
    if len(selected) < 2:
        extras = [m for m in player_moves if m.classification == "best" and m not in selected]
        selected.extend(extras[: 2 - len(selected)])
    selected.sort(key=lambda m: m.ply)
    return selected


def build_rule_report(
    *,
    review: GameReview,
    side: Side,
    lang: Lang,
    phases: list[PhaseStat],
    selected_moves: list[MoveAnalysis],
) -> PlayerReportAI:
    player_name = review.metadata.white if side == "white" else review.metadata.black
    summary = review.summary_white if side == "white" else review.summary_black
    counts = summary.counts
    blunders = counts.get("blunder", 0)
    mistakes = counts.get("mistake", 0) + counts.get("miss", 0)
    brilliants = counts.get("brilliant", 0) + counts.get("great", 0)
    inaccuracies = counts.get("inaccuracy", 0)

    active_phases = [p for p in phases if p.move_count > 0]
    best_phase = max(active_phases, key=lambda p: p.accuracy, default=None)
    worst_phase = min(active_phases, key=lambda p: p.accuracy, default=None)

    phase_names_tr = {"opening": "Açılış", "middlegame": "Orta Oyun", "endgame": "Oyun Sonu"}
    phase_names_en = {"opening": "Opening", "middlegame": "Middlegame", "endgame": "Endgame"}

    if lang == "tr":
        mm_list = summary.missed_mates
        mm_summary_tr = (
            f" Ayrıca oyun boyunca {len(mm_list)} kez zorunlu mat şansını kaçırdın "
            f"({', '.join(f'M#{x.mate_in}' for x in mm_list[:4])})."
            if mm_list
            else ""
        )
        headline = f"{player_name} — Kişisel Maç Analiz ve Gelişim Raporu"
        exec_sum = (
            f"Bu maçta %{summary.accuracy:.1f} doğruluk ve yaklaşık ~{summary.estimated_elo} performans Elo ile oynadın. "
            f"Toplamda {brilliants} parlak/harika hamle, {inaccuracies} küçük hata, {mistakes} basit hata/kaçırılan fırsat ve {blunders} kritik hata kaydedildi."
            f"{mm_summary_tr} "
            f"Maçın en belirleyici kırılma anlarını aşağıda tahta diyagramları ve motor devam yollarıyla inceleyebilirsin."
        )
        strengths = [
            f"Genel doğruluk skorun %{summary.accuracy:.1f} seviyesinde (ort. {summary.avg_cp_loss:.1f} cp kayıp).",
            f"{counts.get('best', 0)} kez motorun birinci tercihini buldun" + (f" ve {brilliants} parlak/harika hamle ürettin." if brilliants else "."),
            (
                f"En güçlü fazın {phase_names_tr[best_phase.phase]} oldu (%{best_phase.accuracy:.1f} doğruluk)."
                if best_phase
                else "Disiplinli hamle temposu korundu."
            ),
        ]
        weaknesses = [
            (
                f"{blunders} kritik hata maçın sonucunu veya kazanma şansını doğrudan etkiledi."
                if blunders > 0
                else "Büyük kritik hata yapmadın ancak küçük doğruluk kayıplarını azaltabilirsin."
            ),
            (
                f"En zorlandığın faz {phase_names_tr[worst_phase.phase]} (%{worst_phase.accuracy:.1f} doğruluk)."
                if worst_phase
                else "Zaman ve pozisyon geçişlerinde dikkat gerekiyor."
            ),
            f"{mistakes} basit hata / kaçırılan taktik fırsat bulunuyor.",
        ]
        move_notes = [
            ReportMoveNote(
                ply=m.ply,
                title=f"{m.move_number}.{'...' if m.side == 'black' else ''} {m.san}",
                why=m.explanation.tr,
                lesson=(
                    f"Benzer konumlarda hamle öncesi {m.best_move_san} gibi aday hamleleri ve rakip tehditlerini kontrol et."
                    if m.classification in ("inaccuracy", "mistake", "miss", "blunder") and m.best_move_san
                    else "Bu tip aktif/taktik fikirleri kendi maçlarında tekrar aramaya devam et."
                ),
            )
            for m in selected_moves
        ]
        action_plan = [
            "Kritik hataların (??) olduğu her diyagramda rakibin bir sonraki hamlesini ('Şah, alış, tehdit') yüksek sesle kontrol et.",
            "Günde 10–15 dakika çatal, açmaz ve asılı taş temalı taktik bulmacalar çöz.",
            (
                f"Öncelikle {phase_names_tr[worst_phase.phase]} fazına yönelik temel plan ve prensipleri gözden geçir."
                if worst_phase
                else "Açılış sonrası orta oyun planlarına odaklan."
            ),
            f"Oynanan açılış ({review.metadata.opening_name or 'standart açılış'}) hakkında 5–10 dakikalık hızlı teori tekrarı yap.",
        ]
    else:
        mm_list = summary.missed_mates
        mm_summary_en = (
            f" You also missed {len(mm_list)} forced checkmate sequence(s) "
            f"({', '.join(f'M#{x.mate_in}' for x in mm_list[:4])})."
            if mm_list
            else ""
        )
        headline = f"{player_name} — Personalized Game Review & Coaching Report"
        exec_sum = (
            f"You achieved {summary.accuracy:.1f}% accuracy with an estimated ~{summary.estimated_elo} performance rating in this game. "
            f"You recorded {brilliants} brilliant/great moves, {inaccuracies} inaccuracies, {mistakes} mistakes/misses, and {blunders} blunders."
            f"{mm_summary_en} "
            f"Below are your highest-impact turning points with visual board diagrams and verified engine continuations."
        )
        strengths = [
            f"Overall accuracy reached {summary.accuracy:.1f}% ({summary.avg_cp_loss:.1f} avg centipawn loss).",
            f"Found the engine's #1 move {counts.get('best', 0)} times" + (f" and produced {brilliants} brilliant/great moves." if brilliants else "."),
            (
                f"Strongest phase was the {phase_names_en[best_phase.phase]} ({best_phase.accuracy:.1f}% accuracy)."
                if best_phase
                else "Consistent move selection throughout the game."
            ),
        ]
        weaknesses = [
            (
                f"{blunders} blunder(s) significantly swung the evaluation."
                if blunders > 0
                else "No major blunders, focus on tightening minor inaccuracies."
            ),
            (
                f"Most vulnerable phase was the {phase_names_en[worst_phase.phase]} ({worst_phase.accuracy:.1f}% accuracy)."
                if worst_phase
                else "Stay alert during tactical transitions."
            ),
            f"There were {mistakes} mistake(s) / missed tactical opportunities.",
        ]
        move_notes = [
            ReportMoveNote(
                ply=m.ply,
                title=f"{m.move_number}.{'...' if m.side == 'black' else ''} {m.san}",
                why=m.explanation.en,
                lesson=(
                    f"Run a quick blunder check and compare candidate moves like {m.best_move_san} before committing."
                    if m.classification in ("inaccuracy", "mistake", "miss", "blunder") and m.best_move_san
                    else "Keep looking for active, forcing tactical ideas like this in your future games."
                ),
            )
            for m in selected_moves
        ]
        action_plan = [
            "Before every move in critical positions, run the 'Checks, Captures, Threats' checklist for both sides.",
            "Spend 10–15 minutes daily solving tactical puzzles focused on forks, pins, and hanging pieces.",
            (
                f"Review core positional principles for the {phase_names_en[worst_phase.phase]}."
                if worst_phase
                else "Focus on transitioning cleanly from opening to middlegame plans."
            ),
            f"Do a quick 10-minute review of the opening played ({review.metadata.opening_name or 'standard opening'}).",
        ]

    return PlayerReportAI(
        headline=headline,
        executive_summary=exec_sum,
        strengths=strengths,
        weaknesses=weaknesses,
        move_notes=move_notes,
        action_plan=action_plan,
    )


def generate_player_report_content(
    *,
    settings: Settings,
    review: GameReview,
    side: Side,
    lang: Lang,
) -> tuple[PlayerReportAI, list[PhaseStat], list[MoveAnalysis], str]:
    """Return (ai_report, phase_stats, selected_moves, source_label)."""
    phases = compute_phase_stats(review.moves, side)
    selected = select_player_key_moves(review, side, max_moves=8)
    fallback = build_rule_report(
        review=review,
        side=side,
        lang=lang,
        phases=phases,
        selected_moves=selected,
    )

    if not settings.gemini_enabled:
        return fallback, phases, selected, "rule"

    player_name = review.metadata.white if side == "white" else review.metadata.black
    opp_name = review.metadata.black if side == "white" else review.metadata.white
    summary = review.summary_white if side == "white" else review.summary_black
    target_lang = "Turkish" if lang == "tr" else "English"

    payload = {
        "language": target_lang,
        "player": {
            "name": player_name,
            "side": side,
            "opponent": opp_name,
            "elo": review.metadata.white_elo if side == "white" else review.metadata.black_elo,
            "opponent_elo": review.metadata.black_elo if side == "white" else review.metadata.white_elo,
            "result": review.metadata.result,
            "accuracy": summary.accuracy,
            "avg_cp_loss": summary.avg_cp_loss,
            "estimated_elo": summary.estimated_elo,
            "counts": summary.counts,
            "missed_mates": [mm.model_dump() for mm in summary.missed_mates],
            "phases": [p.model_dump() for p in phases],
        },
        "opening": f"{review.metadata.opening_eco or ''} {review.metadata.opening_name or ''}".strip(),
        "key_moves": [
            {
                "ply": m.ply,
                "move": f"{m.move_number}{'...' if m.side == 'black' else '.'} {m.san}",
                "classification": m.classification,
                "eval_before": (
                    f"#{m.mate_before}" if m.mate_before is not None else f"{(m.eval_before_cp or 0) / 100:+.1f}"
                ),
                "eval_after": (
                    f"#{m.mate_after}" if m.mate_after is not None else f"{(m.eval_after_cp or 0) / 100:+.1f}"
                ),
                "win_pct_loss": m.win_pct_loss,
                "best_move_san": m.best_move_san,
                "pv_best_san": m.pv_best_san[:4],
                "pv_after_san": m.pv_after_san[:4],
                "tactics": [t.model_dump(exclude_none=True) for t in m.tactics],
            }
            for m in selected
        ],
    }

    prompt = (
        f"Write a personalized, encouraging, deeply insightful chess coaching report STRICTLY in {target_lang} "
        f"for player '{player_name}' ({side}).\n"
        "CRITICAL RULES:\n"
        "1. Rely ONLY on the verified Stockfish facts below. Never invent tactics or illegal moves.\n"
        "2. Speak directly to the player (second person: 'sen' in Turkish, 'you' in English).\n"
        "3. Include one move_notes entry for EVERY ply listed in key_moves, matching its exact ply integer.\n"
        "4. Always write evaluations in pawn units (e.g. '-1.0' to '+0.8', never raw centipawns like -97 or -435).\n"
        "5. Use standard notation: '4... Na6' for Black (3 dots, no extra period), '4. Nf3' for White.\n"
        "6. Keep terminology natural in the target language (avoid mixing raw English words like 'middlegame', 'blunder', 'inaccuracy' inside Turkish prose when Turkish equivalents exist).\n\n"
        f"{json.dumps(payload, ensure_ascii=False)}"
    )

    try:
        raw_text, used_model, err = _call_interactions(
            settings=settings,
            prompt=prompt,
            schema=PlayerReportAI.model_json_schema(),
        )
        if not raw_text:
            logger.warning("Gemini player report failed: %s", err)
            return fallback, phases, selected, "rule"
        parsed = PlayerReportAI.model_validate_json(raw_text)
        # Ensure every selected move has a note (fill any omitted move from rule fallback)
        notes_by_ply = {n.ply: n for n in parsed.move_notes}
        fb_by_ply = {n.ply: n for n in fallback.move_notes}
        merged_notes = [notes_by_ply.get(m.ply, fb_by_ply[m.ply]) for m in selected]
        parsed.move_notes = merged_notes
        return parsed, phases, selected, f"gemini ({used_model})"
    except Exception as exc:
        logger.warning("Gemini player report parsing failed: %s", exc)
        return fallback, phases, selected, "rule"
