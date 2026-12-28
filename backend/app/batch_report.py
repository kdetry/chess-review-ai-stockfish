from __future__ import annotations

import html
import json
import logging
import re
from datetime import datetime
from typing import Optional

import chess
import chess.svg
from pydantic import BaseModel, Field

from .config import Settings
from .gemini_coach import _call_interactions
from .models import (
    BatchCoachSummary,
    BatchKeyMoment,
    BatchReport,
    Classification,
    Lang,
    LocalizedText,
)
from .report_svg import (
    CHESSCOM_BOARD_COLORS,
    CLASSIFICATION_META,
    _badge_svg_fragment,
    _dashed_arrow_svg_fragment,
)

logger = logging.getLogger(__name__)


class BatchMomentNoteAI(BaseModel):
    game_id: str
    ply: int
    title_tr: str
    title_en: str
    why_tr: str
    why_en: str
    lesson_tr: str
    lesson_en: str


class BatchCoachingAI(BaseModel):
    headline_tr: str
    headline_en: str
    executive_summary_tr: str = Field(description="3-4 sentences in Turkish directly addressing the player.")
    executive_summary_en: str = Field(description="3-4 sentences in English directly addressing the player.")
    strengths_tr: list[str] = Field(description="3 concrete Turkish strengths.")
    strengths_en: list[str] = Field(description="3 concrete English strengths.")
    habits_to_fix_tr: list[str] = Field(description="3 recurring Turkish habits/blind spots.")
    habits_to_fix_en: list[str] = Field(description="3 recurring English habits/blind spots.")
    study_plan_tr: list[str] = Field(description="4-week structured Turkish study plan (4 entries).")
    study_plan_en: list[str] = Field(description="4-week structured English study plan (4 entries).")
    moment_notes: list[BatchMomentNoteAI] = Field(default_factory=list)


def enrich_batch_with_gemini(*, settings: Settings, report: BatchReport) -> bool:
    if not settings.gemini_enabled:
        return False

    payload = {
        "player": report.username,
        "games_analyzed": report.game_count,
        "filter_time_class": report.filter_time_class,
        "record": {"wins": report.wins, "draws": report.draws, "losses": report.losses, "win_rate": report.win_rate},
        "avg_accuracy": report.avg_accuracy,
        "median_accuracy": report.median_accuracy,
        "accuracy_delta_second_vs_first_half": report.accuracy_delta,
        "avg_estimated_elo": report.avg_estimated_elo,
        "avg_cp_loss": report.avg_cp_loss,
        "time_management": report.time_management.model_dump(),
        "conversion": report.conversion.model_dump(),
        "totals": {
            "brilliants": report.total_brilliants,
            "greats": report.total_greats,
            "inaccuracies": report.total_inaccuracies,
            "mistakes": report.total_mistakes,
            "misses": report.total_misses,
            "blunders": report.total_blunders,
            "missed_mates": report.total_missed_mates,
            "missed_mate_breakdown": report.missed_mate_breakdown,
        },
        "by_color": [b.model_dump() for b in report.by_color],
        "by_time_class": [b.model_dump() for b in report.by_time_class],
        "by_phase": [p.model_dump() for p in report.by_phase],
        "openings_best": [o.model_dump() for o in report.openings_best],
        "openings_worst": [o.model_dump() for o in report.openings_worst],
        "tactic_profile": [t.model_dump() for t in report.tactic_profile],
        "key_moments": [
            {
                "game_id": m.game_id,
                "ply": m.ply,
                "move": f"{m.move_number}{'...' if m.side == 'black' else '.'} {m.san}",
                "opponent": m.opponent,
                "phase": m.phase,
                "clock": m.clock,
                "move_time_sec": m.move_time_sec,
                "classification": m.classification,
                "eval_before": (
                    f"#{m.mate_before}" if m.mate_before is not None else f"{(m.eval_before_cp or 0) / 100:+.1f}"
                ),
                "eval_after": (
                    f"#{m.mate_after}" if m.mate_after is not None else f"{(m.eval_after_cp or 0) / 100:+.1f}"
                ),
                "win_pct_loss": m.win_pct_loss,
                "missed_mate_in": m.missed_mate_in,
                "best_move_san": m.best_move_san,
                "pv_best_san": m.pv_best_san[:4],
                "pv_after_san": m.pv_after_san[:4],
            }
            for m in report.key_moments
        ],
    }

    prompt = (
        f"You are an elite bilingual (Turkish & English) chess head coach reviewing {report.game_count} games "
        f"for player '{report.username}'. Produce a structured multi-game progress report.\n"
        "CRITICAL RULES:\n"
        "1. Rely strictly on the verified Stockfish aggregated numbers below. Never invent stats or illegal moves.\n"
        "2. Speak directly to the player ('sen' in Turkish, 'you' in English).\n"
        "3. Use pawn units for evals (e.g. '-1.2' to '+2.5'), never raw centipawns.\n"
        "4. Use standard notation ('5... Qd7' for Black with 3 dots).\n"
        "5. Avoid raw English chess terms like 'blunder', 'middlegame', 'inaccuracy' inside Turkish prose.\n"
        "6. Do NOT label any phase with low_sample=true as the player's strongest phase.\n"
        "7. Reference time management (time trouble vs impulsive blunders), conversion/resilience, and average first blunder move when relevant.\n"
        "8. Provide a 4-week concrete study plan (4 entries each for TR and EN) and one moment_notes item for each key_moment.\n\n"
        f"{json.dumps(payload, ensure_ascii=False)}"
    )

    try:
        raw_text, used_model, err = _call_interactions(
            settings=settings,
            prompt=prompt,
            schema=BatchCoachingAI.model_json_schema(),
        )
        if not raw_text:
            logger.warning("Gemini batch meta-coach failed: %s", err)
            return False
        parsed = BatchCoachingAI.model_validate_json(raw_text)
        report.coach = BatchCoachSummary(
            headline=LocalizedText(tr=parsed.headline_tr.strip(), en=parsed.headline_en.strip()),
            executive_summary=LocalizedText(
                tr=parsed.executive_summary_tr.strip(), en=parsed.executive_summary_en.strip()
            ),
            strengths={"tr": parsed.strengths_tr[:4], "en": parsed.strengths_en[:4]},
            habits_to_fix={"tr": parsed.habits_to_fix_tr[:4], "en": parsed.habits_to_fix_en[:4]},
            study_plan={"tr": parsed.study_plan_tr[:4], "en": parsed.study_plan_en[:4]},
        )
        note_map = {(n.game_id, n.ply): n for n in parsed.moment_notes}
        for m in report.key_moments:
            note = note_map.get((m.game_id, m.ply))
            if note:
                m.coach_title = LocalizedText(tr=note.title_tr.strip(), en=note.title_en.strip())
                m.explanation = LocalizedText(tr=note.why_tr.strip(), en=note.why_en.strip())
                m.coach_lesson = LocalizedText(tr=note.lesson_tr.strip(), en=note.lesson_en.strip())
        report.coach_source = f"gemini ({used_model})"
        report.gemini_used = True
        report.gemini_model = used_model
        return True
    except Exception as exc:
        logger.warning("Gemini batch meta-coach parsing failed: %s", exc)
        return False


def _esc(val: str) -> str:
    return html.escape(val or "")


def _fmt_eval(cp: Optional[int], mate: Optional[int]) -> str:
    if mate is not None:
        return f"#{mate}" if mate > 0 else f"-#{abs(mate)}"
    if cp is None:
        return "0.0"
    p = cp / 100.0
    return f"+{p:.1f}" if p > 0 else f"{p:.1f}"


def _render_moment_board_svg(m: BatchKeyMoment, idx: int, size: int = 166) -> str:
    board = chess.Board(m.fen_before)
    flipped = m.side == "black"
    cls = m.classification
    meta = CLASSIFICATION_META[cls]
    is_error = cls in ("inaccuracy", "mistake", "miss", "blunder") or m.missed_mate_in is not None

    from_sq = chess.parse_square(m.from_square)
    to_sq = chess.parse_square(m.to_square)
    fill: dict[chess.Square, str] = {from_sq: meta["highlight"], to_sq: meta["highlight"]}
    arrows: list[chess.svg.Arrow] = [chess.svg.Arrow(from_sq, to_sq, color=meta["arrow"])]

    if is_error and m.best_move_from and m.best_move_to and m.best_move_uci != (m.from_square + m.to_square):
        b_from = chess.parse_square(m.best_move_from)
        b_to = chess.parse_square(m.best_move_to)
        arrows.append(chess.svg.Arrow(b_from, b_to, color="#69a32f"))
        if b_to not in fill:
            fill[b_to] = "#81b64c50"

    svg = chess.svg.board(
        board=board,
        orientation=chess.BLACK if flipped else chess.WHITE,
        fill=fill,
        arrows=arrows,
        coordinates=True,
        size=size,
        colors=CHESSCOM_BOARD_COLORS,
    )

    overlay = ""
    if cls in ("mistake", "blunder") and m.pv_after_uci:
        overlay += _dashed_arrow_svg_fragment(
            m.pv_after_uci[0],
            flipped,
            marker_id=f"batch-opp-{idx}-{m.ply}",
        )
    overlay += _badge_svg_fragment(m.to_square, flipped, cls)
    return re.sub(r"</svg>\s*$", f"{overlay}</svg>", svg)


def render_batch_trend_svg(report: BatchReport, width: int = 680, height: int = 148) -> str:
    pts = report.game_points
    if not pts:
        return ""
    pad_l, pad_r, pad_t, pad_b = 34.0, 14.0, 14.0, 24.0
    iw = width - pad_l - pad_r
    ih = height - pad_t - pad_b
    n = len(pts)

    def x_for(i: int) -> float:
        return pad_l + (iw / 2.0 if n == 1 else (i / (n - 1)) * iw)

    def y_for(acc: float) -> float:
        clamped = max(0.0, min(100.0, acc))
        return pad_t + (1.0 - clamped / 100.0) * ih

    grid_lines = ""
    for val in (25, 50, 75, 100):
        y = y_for(val)
        grid_lines += (
            f'<line x1="{pad_l}" y1="{y:.1f}" x2="{width - pad_r}" y2="{y:.1f}" '
            f'stroke="#e0ddd5" stroke-dasharray="3 3" stroke-width="0.9" />'
            f'<text x="{pad_l - 6}" y="{y + 3:.1f}" text-anchor="end" '
            f'font-size="9" fill="#77746c" font-family="ui-monospace, monospace">{val}%</text>'
        )

    avg_y = y_for(report.avg_accuracy)
    avg_line = (
        f'<line x1="{pad_l}" y1="{avg_y:.1f}" x2="{width - pad_r}" y2="{avg_y:.1f}" '
        f'stroke="#26c2a3" stroke-dasharray="5 3" stroke-width="1.2" opacity="0.85" />'
    )
    med_val = report.median_accuracy or report.avg_accuracy
    med_y = y_for(med_val)
    med_line = (
        f'<line x1="{pad_l}" y1="{med_y:.1f}" x2="{width - pad_r}" y2="{med_y:.1f}" '
        f'stroke="#4b83b8" stroke-dasharray="2 3" stroke-width="1.2" opacity="0.85" />'
    )

    line_d = " ".join(
        f"{'M' if i == 0 else 'L'} {x_for(i):.1f} {y_for(g.accuracy):.1f}"
        for i, g in enumerate(pts)
    )
    area_d = (
        f"{line_d} L {x_for(n - 1):.1f} {y_for(0):.1f} L {x_for(0):.1f} {y_for(0):.1f} Z"
    )

    circles = ""
    for i, g in enumerate(pts):
        col = "#4f8c26" if g.outcome == "win" else "#ca3431" if g.outcome == "loss" else "#7d7971"
        circles += (
            f'<circle cx="{x_for(i):.1f}" cy="{y_for(g.accuracy):.1f}" r="{4.2 if n <= 12 else 3.2}" '
            f'fill="{col}" stroke="#ffffff" stroke-width="1.2" />'
        )
        if n <= 10 or i == 0 or i == n - 1 or i % max(1, n // 6) == 0:
            circles += (
                f'<text x="{x_for(i):.1f}" y="{height - 7}" text-anchor="middle" '
                f'font-size="8.5" fill="#6d6a62" font-family="ui-monospace, monospace">#{g.index}</text>'
            )

    return (
        f'<svg viewBox="0 0 {width} {height}" width="100%" height="{height}" '
        f'xmlns="http://www.w3.org/2000/svg" style="display:block;background:#faf9f6;border:1px solid #e2dfd6;border-radius:8px;">'
        f"{grid_lines}{avg_line}{med_line}"
        f'<path d="{area_d}" fill="#81b64c" opacity="0.16" />'
        f'<path d="{line_d}" fill="none" stroke="#4f7a24" stroke-width="2.2" />'
        f"{circles}"
        f"</svg>"
    )


_TACTIC_LABELS: dict[Lang, dict[str, str]] = {
    "tr": {
        "hangs_moved_piece": "Oynanan taşı korumasız bırakma",
        "hangs_other_piece": "Başka taşı savunmasız bırakma",
        "allows_fork": "Çatala düşme",
        "missed_fork": "Kaçırılan çatal",
        "missed_free_piece": "Kaçırılan boşta taş",
        "loses_material": "Materyal kaybı",
        "missed_mate": "Kaçırılan zorunlu mat",
        "allows_mate": "Rakibe mat şansı verme",
    },
    "en": {
        "hangs_moved_piece": "Moved piece left hanging",
        "hangs_other_piece": "Other piece left undefended",
        "allows_fork": "Allowed opponent fork",
        "missed_fork": "Missed fork tactic",
        "missed_free_piece": "Missed free piece",
        "loses_material": "Tactical material loss",
        "missed_mate": "Missed forced checkmate",
        "allows_mate": "Allowed forced checkmate",
    },
}

_TERM_LABELS: dict[Lang, dict[str, str]] = {
    "tr": {"checkmate": "Mat", "resignation": "Terk", "timeout": "Süre Bitti", "draw": "Beraberlik", "other": "Diğer"},
    "en": {"checkmate": "Checkmate", "resignation": "Resignation", "timeout": "Timeout", "draw": "Draw", "other": "Other"},
}

_PHASE_LABELS: dict[Lang, dict[str, str]] = {
    "tr": {"opening": "Açılış", "middlegame": "Orta Oyun", "endgame": "Oyun Sonu"},
    "en": {"opening": "Opening", "middlegame": "Middlegame", "endgame": "Endgame"},
}

_CLASS_LABELS: dict[Lang, dict[Classification, str]] = {
    "tr": {
        "brilliant": "Mükemmel", "great": "Harika", "best": "En İyi", "excellent": "Çok İyi",
        "good": "İyi", "book": "Kitap", "inaccuracy": "Küçük Hata", "mistake": "Basit Hata",
        "miss": "Kaçırılan", "blunder": "Kritik Hata",
    },
    "en": {
        "brilliant": "Brilliant", "great": "Great", "best": "Best", "excellent": "Excellent",
        "good": "Good", "book": "Book", "inaccuracy": "Inaccuracy", "mistake": "Mistake",
        "miss": "Miss", "blunder": "Blunder",
    },
}


def render_batch_report_html(report: BatchReport, lang: Lang) -> str:
    is_tr = lang == "tr"
    t_labels = _TACTIC_LABELS[lang]
    p_labels = _PHASE_LABELS[lang]
    c_labels = _CLASS_LABELS[lang]
    term_labels = _TERM_LABELS[lang]
    gen_date = datetime.now().strftime("%d.%m.%Y %H:%M")

    trend_svg = render_batch_trend_svg(report)
    delta_sign = "+" if report.accuracy_delta > 0 else ""
    delta_color = "#4f8c26" if report.accuracy_delta >= 0 else "#ca3431"
    med_acc = report.median_accuracy or report.avg_accuracy

    low_lbl = "Düşük örneklem" if is_tr else "Low sample"
    low_badge_html = f' <span class="low-pill">{low_lbl}</span>'
    phase_rows = "".join(
        f"<tr>"
        f"<td><strong>{_esc(p_labels[p.phase])}</strong>"
        f"{low_badge_html if p.low_sample and p.total_moves > 0 else ''}</td>"
        f"<td>{p.total_moves}</td>"
        f"<td><strong>{f'{p.avg_accuracy:.1f}%' if p.total_moves else '—'}</strong></td>"
        f'<td style="color:#1baca6;font-weight:700">{p.brilliants}</td>'
        f'<td style="color:#d97b1e;font-weight:700">{p.mistakes}</td>'
        f'<td style="color:#ca3431;font-weight:700">{p.blunders}</td>'
        f"</tr>"
        for p in report.by_phase
    )

    color_rows = "".join(
        f"<tr>"
        f"<td><strong>{'Beyaz' if b.key == 'white' else 'Siyah' if is_tr else b.key.title()}</strong></td>"
        f"<td>{b.games}</td>"
        f"<td>{b.wins}/{b.draws}/{b.losses}</td>"
        f"<td><strong>{b.win_rate:.0f}%</strong></td>"
        f"<td><strong>{b.avg_accuracy:.1f}%</strong></td>"
        f"<td>{b.avg_blunders:.1f}</td>"
        f"</tr>"
        for b in report.by_color
    )

    def color_dot(side: Optional[str]) -> str:
        if side == "white":
            return '<span class="sq-dot sq-w"></span>'
        if side == "black":
            return '<span class="sq-dot sq-b"></span>'
        return ""

    opening_rows = "".join(
        f"<tr>"
        f"<td>{color_dot(o.side)}<strong>{_esc(o.eco or '—')}</strong> {_esc(o.name)}</td>"
        f"<td>{o.games}</td>"
        f"<td>{o.wins}/{o.draws}/{o.losses}</td>"
        f"<td><strong>{o.win_rate:.0f}%</strong></td>"
        f"<td><strong>{o.avg_accuracy:.1f}%</strong></td>"
        f"<td>{o.avg_blunders:.1f}</td>"
        f"</tr>"
        for o in report.all_openings[:8]
    )

    max_t = max((t.count for t in report.tactic_profile), default=1)
    tactic_bars = "".join(
        f'<div class="bar-row">'
        f'<span class="bar-lbl">{_esc(t_labels.get(t.tag, t.tag))}</span>'
        f'<div class="bar-track"><div class="bar-fill" style="width:{max(6, t.count / max_t * 100):.0f}%"></div></div>'
        f'<span class="bar-val">{t.count}</span>'
        f"</div>"
        for t in report.tactic_profile[:6]
    )

    tm = report.time_management
    conv = report.conversion
    conv_text = f"{conv.conversion_rate:.0f}% ({conv.converted_wins}/{conv.winning_positions_reached})" if conv.conversion_rate is not None else "—"
    resil_text = f"{conv.resilience_rate:.0f}% ({conv.saved_games}/{conv.losing_positions_faced})" if conv.resilience_rate is not None else "—"
    first_b_text = f"#{conv.avg_first_blunder_move:.1f}" if conv.avg_first_blunder_move is not None else "—"
    term_chips = " ".join(
        f'<span class="term-chip">{_esc(term_labels.get(k, k))}: <strong>{v}</strong></span>'
        for k, v in conv.termination_breakdown.items()
    )

    mm_banner = ""
    if report.total_missed_mates > 0:
        breakdown = ", ".join(f"{k}: {v}" for k, v in report.missed_mate_breakdown.items())
        mm_title = (
            f"Toplam {report.total_missed_mates} Kaçırılan Zorunlu Mat"
            if is_tr
            else f"{report.total_missed_mates} Missed Forced Checkmates"
        )
        mm_banner = f'<div class="mm-banner">⚠ <strong>{mm_title}</strong> ({_esc(breakdown)})</div>'

    strengths_li = "".join(f"<li>{_esc(s)}</li>" for s in report.coach.strengths.get(lang, []))
    habits_li = "".join(f"<li>{_esc(h)}</li>" for h in report.coach.habits_to_fix.get(lang, []))
    plan_cards = "".join(
        f'<div class="plan-item"><div class="plan-num">{i + 1}</div><div class="plan-txt">{_esc(item)}</div></div>'
        for i, item in enumerate(report.coach.study_plan.get(lang, []))
    )

    # Analyzed games grid cards (newest -> oldest, matching the UI)
    games_cards_html = ""
    for g in reversed(report.game_points):
        outcome_cls = "win" if g.outcome == "win" else "loss" if g.outcome == "loss" else "draw"
        outcome_txt = g.outcome.upper()
        color_lbl = ("Beyaz" if g.color == "white" else "Siyah") if is_tr else ("White" if g.color == "white" else "Black")
        moves_txt = f"{g.move_count} {'hamle' if is_tr else 'moves'}" if g.move_count > 0 else "—"
        if g.final_material_diff is not None:
            md = g.final_material_diff
            md_cls = "pos" if md > 0 else "neg" if md < 0 else "eq"
            md_sign = "+" if md > 0 else ""
            md_txt = f"{md_sign}{md} {'puan' if is_tr else 'pts'}"
        else:
            md_cls = "eq"
            md_txt = "—"
        op_parts = []
        if g.opening_eco:
            op_parts.append(f"<strong>{_esc(g.opening_eco)}</strong>")
        if g.opening_name:
            op_parts.append(_esc(g.opening_name))
        opening_html = " ".join(op_parts) if op_parts else ("Standart" if is_tr else "Standard")
        games_cards_html += (
            f'<div class="gm-card gm-{outcome_cls}">'
            f'<div class="gm-top">'
            f'<span class="gm-title">#{g.index} vs {_esc(g.opponent)}</span>'
            f'<span class="gm-acc">{g.accuracy:.1f}%</span>'
            f"</div>"
            f'<div class="gm-mid">'
            f'<span class="gm-meta">{color_dot(g.color)}{_esc(color_lbl)} • {_esc(moves_txt)} • <span class="gm-out out-{outcome_cls}">{outcome_txt}</span></span>'
            f'<span class="gm-bl">{g.blunders}??</span>'
            f"</div>"
            f'<div class="gm-bot">'
            f'<span class="gm-open">{opening_html}</span>'
            f'<span class="gm-mat mat-{md_cls}">{md_txt}</span>'
            f"</div>"
            f'<div class="gm-date">{_esc(g.date)} • {_esc(g.time_class)}</div>'
            f"</div>"
        )

    moments_html = ""
    for idx, m in enumerate(report.key_moments):
        meta = CLASSIFICATION_META[m.classification]
        svg_board = _render_moment_board_svg(m, idx, size=162)
        eval_txt = f"{_fmt_eval(m.eval_before_cp, m.mate_before)} → {_fmt_eval(m.eval_after_cp, m.mate_after)}"
        mm_tag = (
            f'<span class="drop-pill">{"M#" + str(m.missed_mate_in) + " Kaçırıldı" if is_tr else "Missed M#" + str(m.missed_mate_in)}</span>'
            if m.missed_mate_in
            else ""
        )
        ctx_parts = []
        if m.phase:
            ctx_parts.append(p_labels.get(m.phase, m.phase))
        if m.clock:
            clk_txt = f"⏱ {m.clock}"
            if m.move_time_sec is not None:
                clk_txt += f" ({m.move_time_sec:.1f}s)"
            ctx_parts.append(clk_txt)
        ctx_line = f' &nbsp;•&nbsp; {_esc(" • ".join(ctx_parts))}' if ctx_parts else ""

        best_line = (
            f'<div class="line-box good"><strong>{"En iyi devam" if is_tr else "Best line"}:</strong> '
            f'<span class="mono">{_esc(" ".join(m.pv_best_san[:5]))}</span></div>'
            if m.best_move_san and m.best_move_san != m.san
            else ""
        )
        lesson_html = (
            f'<div class="lesson-box"><strong>{"Ders" if is_tr else "Takeaway"}:</strong> {_esc(getattr(m.coach_lesson, lang))}</div>'
            if m.coach_lesson
            else ""
        )
        title_html = (
            f'<div class="moment-title">{_esc(getattr(m.coach_title, lang))}</div>'
            if m.coach_title
            else ""
        )
        moments_html += f"""
        <div class="moment-card" style="border-left: 5px solid {meta['bg']};">
          <div class="board-col">{svg_board}</div>
          <div class="info-col">
            <div class="moment-head">
              <span class="moment-badge" style="background:{meta['bg']}">{_esc(meta['symbol'])}</span>
              <div>
                <div class="moment-move">
                  {m.move_number}{'...' if m.side == 'black' else '.'} {_esc(m.san)}
                  <span class="moment-cls" style="color:{meta['color']}">{_esc(c_labels[m.classification])}</span>
                  {mm_tag}
                </div>
                <div class="moment-eval">
                  vs <strong>{_esc(m.opponent)}</strong> ({_esc(m.date)}) &nbsp;•&nbsp;
                  <span class="mono">{eval_txt}</span>{ctx_line}
                </div>
              </div>
            </div>
            {title_html}
            <p class="moment-why">{_esc(getattr(m.explanation, lang))}</p>
            {best_line}
            {lesson_html}
          </div>
        </div>"""

    coach_badge_html = (
        f'<span class="coach-pill">✦ {_esc(report.coach_source.upper())}</span>'
        if report.gemini_used
        else f'<span class="coach-pill rule">{_esc("TAKTİK MOTORU" if is_tr else "TACTIC ENGINE")}</span>'
    )
    return f"""<!doctype html>
<html lang="{lang}">
<head>
  <meta charset="utf-8" />
  <title>{_esc(getattr(report.coach.headline, lang))}</title>
  <style>
    @page {{ size: A4; margin: 11mm 11mm 12mm 11mm; }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Inter, Helvetica, Arial, sans-serif;
      color: #1f201d; background: #fff; font-size: 10.5px; line-height: 1.44;
      -webkit-print-color-adjust: exact; print-color-adjust: exact;
    }}
    .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }}
    .hero {{
      background: linear-gradient(135deg, #1b2216 0%, #2a3a1e 100%); color: #f4f2ec;
      border-radius: 12px; padding: 15px 18px; margin-bottom: 10px;
      display: flex; justify-content: space-between; align-items: center; gap: 14px;
    }}
    .hero-tag {{ font-size: 8.5px; letter-spacing: 1.3px; text-transform: uppercase; color: #a9d971; font-weight: 700; margin-bottom: 3px; }}
    .hero h1 {{ margin: 0 0 4px 0; font-size: 18px; line-height: 1.2; font-weight: 800; }}
    .hero-meta {{ font-size: 10px; color: #d6d3c9; }}
    .hero-score {{ text-align: center; background: #fff; color: #1e201b; border-radius: 10px; padding: 8px 14px; min-width: 112px; }}
    .hero-score .val {{ font-size: 23px; font-weight: 900; line-height: 1.05; color: #4f7a24; }}
    .hero-score .lbl {{ font-size: 8px; text-transform: uppercase; color: #66635c; font-weight: 700; margin-top: 2px; }}
    .kpi-grid {{ display: grid; grid-template-columns: repeat(5, 1fr); gap: 6px; margin-bottom: 10px; }}
    .kpi {{ background: #f6f5f1; border: 1px solid #e3e0d8; border-radius: 8px; padding: 6px 7px; text-align: center; }}
    .kpi .k-val {{ font-size: 13.5px; font-weight: 800; }}
    .kpi .k-lbl {{ font-size: 8px; color: #6d6a62; text-transform: uppercase; margin-top: 1px; font-weight: 600; }}
    .section {{ margin-bottom: 10px; break-inside: avoid; }}
    .section-title {{
      font-size: 11px; font-weight: 800; text-transform: uppercase; letter-spacing: 0.6px;
      color: #2c3820; border-bottom: 2px solid #81b64c; padding-bottom: 2px; margin: 0 0 7px 0;
    }}
    .exec-box {{ background: #f6f8f2; border: 1px solid #d7e4c5; border-left: 4px solid #26c2a3; border-radius: 8px; padding: 10px 12px; font-size: 10.6px; line-height: 1.5; }}
    .coach-pill {{ display: inline-block; margin-left: 6px; padding: 1px 6px; border-radius: 999px; font-size: 7.8px; font-weight: 800; letter-spacing: 0.4px; background: #1d423b; color: #7ef0da; vertical-align: middle; }}
    .coach-pill.rule {{ background: #e8e5dc; color: #54514a; }}
    .mm-banner {{
      background: #fdf0ee; border: 1px solid #f0bfb8; border-left: 4px solid #ca3431;
      border-radius: 7px; padding: 6px 10px; margin-bottom: 10px; color: #8c1e1b; font-size: 10px;
    }}
    .two-col {{ display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }}
    .box-card {{ border-radius: 8px; padding: 9px 11px; border: 1px solid #e2dfd6; }}
    .box-card.strength {{ background: #f2f8ec; border-color: #cde0b6; }}
    .box-card.weakness {{ background: #fdf3f1; border-color: #f2cbc4; }}
    .box-card.metric {{ background: #f6f5f1; border-color: #dfdCD3; }}
    .box-card h3 {{ margin: 0 0 5px 0; font-size: 10.5px; font-weight: 800; }}
    .box-card ul {{ margin: 0; padding-left: 14px; }}
    .box-card li {{ margin-bottom: 3px; font-size: 10px; }}
    .stat-line {{ display: flex; justify-content: space-between; padding: 3px 0; border-bottom: 1px solid #e6e3db; font-size: 10px; }}
    .stat-line:last-child {{ border-bottom: none; }}
    .term-chip {{ display: inline-block; background: #fff; border: 1px solid #dedbd2; border-radius: 5px; padding: 1px 6px; font-size: 9px; margin: 3px 4px 0 0; }}
    table.data {{ width: 100%; border-collapse: collapse; font-size: 9.8px; }}
    table.data th, table.data td {{ padding: 4px 6px; border-bottom: 1px solid #e5e2da; text-align: center; }}
    table.data th {{ background: #f0eee8; font-size: 8.6px; text-transform: uppercase; color: #5a5750; }}
    table.data td:first-child, table.data th:first-child {{ text-align: left; }}
    .sq-dot {{ display: inline-block; width: 8px; height: 8px; border-radius: 2px; margin-right: 5px; vertical-align: middle; border: 1px solid #777; }}
    .sq-w {{ background: #f7f5ee; }}
    .sq-b {{ background: #262522; }}
    .low-pill {{ display: inline-block; font-size: 7.5px; background: #fff3d6; color: #8c6200; border: 1px solid #e6cb85; padding: 0 4px; border-radius: 4px; margin-left: 4px; font-weight: 700; }}
    .bar-row {{ display: grid; grid-template-columns: 165px 1fr 28px; gap: 8px; align-items: center; margin-bottom: 4px; font-size: 9.8px; }}
    .bar-track {{ height: 9px; background: #eceae3; border-radius: 5px; overflow: hidden; }}
    .bar-fill {{ height: 100%; background: linear-gradient(90deg, #e58f2a, #ca3431); border-radius: 5px; }}
    .bar-val {{ text-align: right; font-weight: 800; font-family: ui-monospace, monospace; }}
    .page-break {{ page-break-before: always; }}
    .moment-card {{
      display: grid; grid-template-columns: 166px 1fr; gap: 10px; background: #faf9f6;
      border: 1px solid #e2dfd6; border-radius: 9px; padding: 6px 8px; margin-bottom: 6px;
      break-inside: avoid; align-items: start;
    }}
    .board-col svg {{ display: block; border-radius: 5px; width: 162px; height: 162px; }}
    .moment-head {{ display: flex; align-items: center; gap: 7px; margin-bottom: 3px; }}
    .moment-badge {{ width: 24px; height: 24px; border-radius: 999px; color: #fff; font-weight: 800; font-size: 10px; display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0; }}
    .moment-move {{ font-size: 12px; font-weight: 800; }}
    .moment-cls {{ font-size: 9.8px; font-weight: 700; margin-left: 4px; }}
    .moment-eval {{ font-size: 8.9px; color: #67645c; }}
    .drop-pill {{ display: inline-block; margin-left: 4px; padding: 0 5px; border-radius: 4px; background: #fde4e0; color: #b8291d; font-weight: 700; font-size: 8.3px; }}
    .moment-title {{ font-weight: 800; font-size: 10.2px; color: #2b381e; margin-bottom: 2px; }}
    .moment-why {{ margin: 0 0 4px 0; font-size: 9.5px; color: #2a2b27; }}
    .line-box {{ border-radius: 5px; padding: 2px 6px; margin-bottom: 3px; font-size: 9px; }}
    .line-box.good {{ background: #edf6e3; border: 1px solid #cce2b2; color: #2e4c11; }}
    .lesson-box {{ padding: 3px 6px; border-radius: 5px; background: #eef6f5; border: 1px solid #c2dfdb; color: #164f4b; font-size: 9px; }}
    .plan-item {{ display: flex; align-items: flex-start; gap: 8px; padding: 7px 10px; background: #f6f5f1; border: 1px solid #e2dfd6; border-radius: 7px; margin-bottom: 5px; break-inside: avoid; }}
    .plan-num {{ width: 20px; height: 20px; border-radius: 999px; background: #4f7a24; color: #fff; font-weight: 800; font-size: 10px; display: flex; align-items: center; justify-content: center; flex-shrink: 0; }}
    .plan-txt {{ font-size: 10.2px; padding-top: 1px; }}
    .footer {{ margin-top: 8px; padding-top: 5px; border-top: 1px solid #dfdcd4; display: flex; justify-content: space-between; font-size: 8.5px; color: #7c7971; break-inside: avoid; }}
    .legend {{ font-size: 8.6px; color: #6b6860; margin-top: 3px; display: flex; flex-wrap: wrap; gap: 11px; }}
    .lg-dot {{ display: inline-block; width: 8px; height: 8px; border-radius: 999px; margin-right: 4px; vertical-align: middle; }}
    .lg-dash {{ display: inline-block; width: 12px; height: 0; border-top: 2px dashed #8b2d86; margin-right: 4px; vertical-align: middle; }}
    .gm-grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px; }}
    .gm-card {{
      background: #f8f7f3; border: 1px solid #dfdcd3; border-left: 3px solid #9b968c;
      border-radius: 7px; padding: 5px 7px; break-inside: avoid; font-size: 8.6px; line-height: 1.32;
    }}
    .gm-card.gm-win {{ border-left-color: #4f8c26; }}
    .gm-card.gm-loss {{ border-left-color: #ca3431; }}
    .gm-card.gm-draw {{ border-left-color: #7d7971; }}
    .gm-top {{ display: flex; justify-content: space-between; align-items: center; gap: 4px; margin-bottom: 2px; }}
    .gm-title {{ font-weight: 800; color: #1f201d; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
    .gm-acc {{ font-family: ui-monospace, monospace; font-weight: 800; color: #4f7a24; flex-shrink: 0; }}
    .gm-mid {{ display: flex; justify-content: space-between; align-items: center; gap: 4px; color: #4e4b45; margin-bottom: 2px; }}
    .gm-meta {{ white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
    .gm-bl {{ font-family: ui-monospace, monospace; font-weight: 700; color: #b8291d; flex-shrink: 0; }}
    .gm-out {{ font-weight: 800; font-size: 7.8px; padding: 0 3px; border-radius: 3px; }}
    .out-win {{ background: #e3f2d3; color: #366316; }}
    .out-loss {{ background: #fbe1de; color: #9b1f1c; }}
    .out-draw {{ background: #ebe9e2; color: #54514a; }}
    .gm-bot {{ display: flex; justify-content: space-between; align-items: center; gap: 4px; margin-bottom: 1px; }}
    .gm-open {{ color: #6b5335; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; font-size: 8px; }}
    .gm-mat {{ font-family: ui-monospace, monospace; font-weight: 800; font-size: 8px; padding: 0 4px; border-radius: 3px; flex-shrink: 0; }}
    .mat-pos {{ background: #e3f2d3; color: #366316; }}
    .mat-neg {{ background: #fbe1de; color: #9b1f1c; }}
    .mat-eq {{ background: #ebe9e2; color: #54514a; }}
    .gm-date {{ color: #87837b; font-size: 7.6px; font-family: ui-monospace, monospace; }}
  </style>
</head>
<body>
  <!-- PAGE 1: Executive Overview, Trend, Phases, Color & Openings -->
  <div class="hero">
    <div>
      <div class="hero-tag">
        {'✦ ' + _esc(report.coach_source.upper()) if report.gemini_used else 'CHESS REVIEW STUDIO'}
        • {report.game_count} {'MAÇ' if is_tr else 'GAMES'}
        {f'• {_esc(report.filter_time_class.upper())}' if report.filter_time_class != 'all' else ''}
      </div>
      <h1>{_esc(getattr(report.coach.headline, lang))}</h1>
      <div class="hero-meta">
        <strong>{_esc(report.username)}</strong> &nbsp;•&nbsp; {report.game_count} {'maç' if is_tr else 'games'}
        &nbsp;•&nbsp; {report.wins}G / {report.draws}B / {report.losses}M ({report.win_rate:.0f}%)
        &nbsp;•&nbsp; {'Derinlik' if is_tr else 'Depth'} {report.depth}
      </div>
    </div>
    <div class="hero-score">
      <div class="val">{report.avg_accuracy:.1f}%</div>
      <div class="lbl">{'Ort.' if is_tr else 'Avg'} • {'Medyan' if is_tr else 'Med'} {med_acc:.1f}%</div>
    </div>
  </div>

  <div class="kpi-grid">
    <div class="kpi"><div class="k-val">{med_acc:.1f}%</div><div class="k-lbl">{'Medyan Doğruluk' if is_tr else 'Median Acc'}</div></div>
    <div class="kpi"><div class="k-val" style="color:{delta_color}">{delta_sign}{report.accuracy_delta:.1f}%</div><div class="k-lbl">{'Gelişim Trendi' if is_tr else 'Trend Delta'}</div></div>
    <div class="kpi"><div class="k-val">~{report.avg_estimated_elo}</div><div class="k-lbl">{'Ort. Elo' if is_tr else 'Avg Rating'}</div></div>
    <div class="kpi"><div class="k-val" style="color:#4f7a24">{conv_text.split(' ')[0]}</div><div class="k-lbl">{'Dönüştürme (+3)' if is_tr else 'Conversion (+3)'}</div></div>
    <div class="kpi"><div class="k-val" style="color:#ca3431">{first_b_text}</div><div class="k-lbl">{'İlk Kritik Hata' if is_tr else 'Avg 1st Blunder'}</div></div>
  </div>

  {mm_banner}

  <div class="section">
    <h2 class="section-title">{'Genel Gelişim Değerlendirmesi' if is_tr else 'Overall Coaching Assessment'} {coach_badge_html}</h2>
    <div class="exec-box">{_esc(getattr(report.coach.executive_summary, lang))}</div>
  </div>

  <div class="section">
    <h2 class="section-title">{'Doğruluk Trendi (Eski → Yeni)' if is_tr else 'Accuracy Trend (Oldest → Newest)'}</h2>
    {trend_svg}
    <div class="legend">
      <span><span class="lg-dot" style="background:#4f8c26"></span>{'Galibiyet' if is_tr else 'Win'}</span>
      <span><span class="lg-dot" style="background:#7d7971"></span>{'Beraberlik' if is_tr else 'Draw'}</span>
      <span><span class="lg-dot" style="background:#ca3431"></span>{'Mağlubiyet' if is_tr else 'Loss'}</span>
      <span>• {'Turkuaz kesikli: ortalama' if is_tr else 'Teal dashed: average'}</span>
      <span>• {'Mavi noktalı: medyan' if is_tr else 'Blue dotted: median'}</span>
    </div>
  </div>

  <div class="section two-col">
    <div>
      <h2 class="section-title">{'Faz Bazlı Performans' if is_tr else 'Phase Performance'}</h2>
      <table class="data">
        <thead><tr><th>{'Faz' if is_tr else 'Phase'}</th><th>{'Hamle' if is_tr else 'Moves'}</th><th>{'Doğruluk' if is_tr else 'Acc'}</th><th>!!/!</th><th>?</th><th>??</th></tr></thead>
        <tbody>{phase_rows}</tbody>
      </table>
    </div>
    <div>
      <h2 class="section-title">{'Renk Bazlı Performans' if is_tr else 'Performance by Color'}</h2>
      <table class="data">
        <thead><tr><th>{'Renk' if is_tr else 'Color'}</th><th>{'Maç' if is_tr else 'Games'}</th><th>G/B/M</th><th>{'Puan%' if is_tr else 'Score%'}</th><th>{'Doğr.' if is_tr else 'Acc'}</th><th>??/Maç</th></tr></thead>
        <tbody>{color_rows}</tbody>
      </table>
    </div>
  </div>

  <div class="section">
    <h2 class="section-title">{'Açılış Karnesi (Renk Ayrımıyla)' if is_tr else 'Opening Scorecard (By Color)'}</h2>
    <table class="data">
      <thead><tr><th>{'Açılış' if is_tr else 'Opening'}</th><th>{'Maç' if is_tr else 'Games'}</th><th>G/B/M</th><th>{'Puan%' if is_tr else 'Score%'}</th><th>{'Ort. Doğruluk' if is_tr else 'Avg Acc'}</th><th>??/Maç</th></tr></thead>
      <tbody>{opening_rows}</tbody>
    </table>
  </div>

  <!-- PAGE 2: Time Management, Conversion/Resilience, Tactics, Coaching & 4-Week Plan -->
  <div class="page-break"></div>

  <div class="section two-col">
    <div class="box-card metric">
      <h3>{'⏱ Zaman Yönetimi & Dürtüsel Hata' if is_tr else '⏱ Time Management & Impulsive Errors'}</h3>
      {f'''
      <div class="stat-line"><span>{'Saat verisi olan maç' if is_tr else 'Games with clock data'}</span><strong>{tm.games_with_clock}</strong></div>
      <div class="stat-line"><span>{'Zaman sıkışmasında ?? (< ' + str(int(tm.low_time_threshold_sec)) + 's)' if is_tr else 'Blunders in time trouble (< ' + str(int(tm.low_time_threshold_sec)) + 's)'}</span><strong>{tm.blunders_in_time_trouble}/{tm.total_blunders_with_clock} ({tm.blunder_time_trouble_pct:.0f}%)</strong></div>
      <div class="stat-line"><span>{'Dürtüsel ?? (< ' + str(tm.impulsive_threshold_sec) + 's)' if is_tr else 'Impulsive blunders (< ' + str(tm.impulsive_threshold_sec) + 's)'}</span><strong style="color:#ca3431">{tm.impulsive_blunders}</strong></div>
      <div class="stat-line"><span>{'Dürtüsel ? (< ' + str(tm.impulsive_threshold_sec) + 's)' if is_tr else 'Impulsive mistakes (< ' + str(tm.impulsive_threshold_sec) + 's)'}</span><strong style="color:#d97b1e">{tm.impulsive_mistakes}</strong></div>
      <div class="stat-line"><span>{'Ortalama hamle süresi' if is_tr else 'Average move time'}</span><strong>{f"{tm.avg_move_time_sec:.1f}s" if tm.avg_move_time_sec is not None else "—"}</strong></div>
      ''' if tm.games_with_clock > 0 else f'<div style="color:#6d6a62;font-size:10px;">{"Bu maç setinde saat ([%clk]) verisi bulunamadı." if is_tr else "No clock ([%clk]) data found in this batch."}</div>'}
    </div>

    <div class="box-card metric">
      <h3>{'🎯 Dönüştürme, Direnç & Sonlanma' if is_tr else '🎯 Conversion, Resilience & Finishes'}</h3>
      <div class="stat-line"><span>{'Kazanç dönüştürme (+3.0)' if is_tr else 'Win conversion (+3.0)'}</span><strong style="color:#4f7a24">{conv_text}</strong></div>
      <div class="stat-line"><span>{'Direnç / kurtarma (-3.0)' if is_tr else 'Resilience / saved (-3.0)'}</span><strong style="color:#4b83b8">{resil_text}</strong></div>
      <div class="stat-line"><span>{'Ort. ilk kritik hata hamlesi' if is_tr else 'Avg first blunder move'}</span><strong>{first_b_text}</strong></div>
      <div class="stat-line"><span>{'Toplam parlak / harika' if is_tr else 'Total brilliant / great'}</span><strong style="color:#1baca6">{report.total_brilliants + report.total_greats}</strong></div>
      <div style="margin-top:5px;">{term_chips}</div>
    </div>
  </div>

  {f'<div class="section"><h2 class="section-title">{"Tekrar Eden Taktik Hata Profili" if is_tr else "Recurring Tactical Profile"}</h2>{tactic_bars}</div>' if tactic_bars else ''}

  <div class="section two-col">
    <div class="box-card strength">
      <h3>{'✓ Güçlü Yönlerin' if is_tr else '✓ Key Strengths'}</h3>
      <ul>{strengths_li}</ul>
    </div>
    <div class="box-card weakness">
      <h3>{'! Düzeltilmesi Gereken Alışkanlıklar' if is_tr else '! Habits to Fix'}</h3>
      <ul>{habits_li}</ul>
    </div>
  </div>

  <div class="section">
    <h2 class="section-title">{'4 Haftalık Kişisel Çalışma Programı' if is_tr else '4-Week Personalized Study Plan'}</h2>
    {plan_cards}
  </div>

  <!-- PAGE 3+: Instructive Key Moments with Vector Boards & Dashed Opponent Reply -->
  <div class="page-break"></div>

  <div style="margin-bottom:10px;">
    <h2 class="section-title">{'Set Genelindeki En Öğretici Kırılma Anları' if is_tr else 'Most Instructive Moments Across Batch'} ({len(report.key_moments)})</h2>
    <div class="legend" style="margin-bottom:7px;">
      <span><span class="lg-dot" style="background:#ca3431"></span>{'Oynanan hatalı hamle' if is_tr else 'Played mistake/blunder'}</span>
      <span><span class="lg-dot" style="background:#69a32f"></span>{'En iyi hamle (Stockfish)' if is_tr else 'Best move (Stockfish)'}</span>
      <span><span class="lg-dash"></span>{'Rakibin cezalandıran cevabı' if is_tr else 'Opponent punishing reply'}</span>
    </div>
    {moments_html}
  </div>

  <!-- ANALYZED GAMES LIST -->
  <div class="page-break"></div>
  <div style="margin-bottom:10px;">
    <h2 class="section-title">{'Analiz Edilen Maçlar' if is_tr else 'Analyzed Games'} ({len(report.game_points)})</h2>
    <div class="legend" style="margin-bottom:6px;">
      <span>• {'Renk, hamle sayısı, sonuç (WIN/LOSS/DRAW), bitiş materyal puan farkı (+/- puan) ve açılış bilgisi.' if is_tr else 'Color, total moves, outcome (WIN/LOSS/DRAW), final material balance (+/- pts), and opening.'}</span>
    </div>
    <div class="gm-grid">{games_cards_html}</div>
  </div>

  <div class="footer">
    <span>Chess Review Studio • {report.game_count} {'maç' if is_tr else 'games'} • Stockfish (depth {report.depth}) • Coach: {_esc(report.coach_source)}</span>
    <span>{gen_date}</span>
  </div>
</body>
</html>"""
