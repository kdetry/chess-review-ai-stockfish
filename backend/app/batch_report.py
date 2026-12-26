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
        "accuracy_delta_second_vs_first_half": report.accuracy_delta,
        "avg_estimated_elo": report.avg_estimated_elo,
        "avg_cp_loss": report.avg_cp_loss,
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
        "6. Provide a 4-week concrete study plan (4 entries each for TR and EN) and one moment_notes item for each key_moment.\n\n"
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


def _render_moment_board_svg(m: BatchKeyMoment, size: int = 196) -> str:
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
    badge = _badge_svg_fragment(m.to_square, flipped, cls)
    return re.sub(r"</svg>\s*$", f"{badge}</svg>", svg)


def render_batch_trend_svg(report: BatchReport, width: int = 680, height: int = 152) -> str:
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
        f'stroke="#26c2a3" stroke-dasharray="5 3" stroke-width="1.2" opacity="0.8" />'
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
        f"{grid_lines}{avg_line}"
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
    gen_date = datetime.now().strftime("%d.%m.%Y %H:%M")

    trend_svg = render_batch_trend_svg(report)
    delta_sign = "+" if report.accuracy_delta > 0 else ""
    delta_color = "#4f8c26" if report.accuracy_delta >= 0 else "#ca3431"

    # Phase rows
    phase_rows = "".join(
        f"<tr>"
        f"<td><strong>{_esc(p_labels[p.phase])}</strong></td>"
        f"<td>{p.total_moves}</td>"
        f"<td><strong>{f'{p.avg_accuracy:.1f}%' if p.total_moves else '—'}</strong></td>"
        f'<td style="color:#1baca6;font-weight:700">{p.brilliants}</td>'
        f'<td style="color:#d97b1e;font-weight:700">{p.mistakes}</td>'
        f'<td style="color:#ca3431;font-weight:700">{p.blunders}</td>'
        f"</tr>"
        for p in report.by_phase
    )

    # Color rows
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

    # Openings table (top 8)
    opening_rows = "".join(
        f"<tr>"
        f"<td><strong>{_esc(o.eco or '—')}</strong> {_esc(o.name)}</td>"
        f"<td>{o.games}</td>"
        f"<td>{o.wins}/{o.draws}/{o.losses}</td>"
        f"<td><strong>{o.win_rate:.0f}%</strong></td>"
        f"<td><strong>{o.avg_accuracy:.1f}%</strong></td>"
        f"<td>{o.avg_blunders:.1f}</td>"
        f"</tr>"
        for o in report.all_openings[:8]
    )

    # Tactics bars
    max_t = max((t.count for t in report.tactic_profile), default=1)
    tactic_bars = "".join(
        f'<div class="bar-row">'
        f'<span class="bar-lbl">{_esc(t_labels.get(t.tag, t.tag))}</span>'
        f'<div class="bar-track"><div class="bar-fill" style="width:{max(6, t.count / max_t * 100):.0f}%"></div></div>'
        f'<span class="bar-val">{t.count}</span>'
        f"</div>"
        for t in report.tactic_profile[:6]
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

    # Key moments with vector SVG boards
    moments_html = ""
    for m in report.key_moments:
        meta = CLASSIFICATION_META[m.classification]
        svg_board = _render_moment_board_svg(m, size=162)
        eval_txt = f"{_fmt_eval(m.eval_before_cp, m.mate_before)} → {_fmt_eval(m.eval_after_cp, m.mate_after)}"
        mm_tag = (
            f'<span class="drop-pill">{"M#" + str(m.missed_mate_in) + " Kaçırıldı" if is_tr else "Missed M#" + str(m.missed_mate_in)}</span>'
            if m.missed_mate_in
            else ""
        )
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
                  <span class="mono">{eval_txt}</span>
                </div>
              </div>
            </div>
            {title_html}
            <p class="moment-why">{_esc(getattr(m.explanation, lang))}</p>
            {best_line}
            {lesson_html}
          </div>
        </div>"""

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
      border-radius: 12px; padding: 16px 18px; margin-bottom: 10px;
      display: flex; justify-content: space-between; align-items: center; gap: 14px;
    }}
    .hero-tag {{ font-size: 8.5px; letter-spacing: 1.3px; text-transform: uppercase; color: #a9d971; font-weight: 700; margin-bottom: 3px; }}
    .hero h1 {{ margin: 0 0 4px 0; font-size: 18px; line-height: 1.2; font-weight: 800; }}
    .hero-meta {{ font-size: 10px; color: #d6d3c9; }}
    .hero-score {{ text-align: center; background: #fff; color: #1e201b; border-radius: 10px; padding: 8px 14px; min-width: 104px; }}
    .hero-score .val {{ font-size: 24px; font-weight: 900; line-height: 1.05; color: #4f7a24; }}
    .hero-score .lbl {{ font-size: 8.5px; text-transform: uppercase; color: #66635c; font-weight: 700; margin-top: 2px; }}
    .kpi-grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 7px; margin-bottom: 10px; }}
    .kpi {{ background: #f6f5f1; border: 1px solid #e3e0d8; border-radius: 8px; padding: 7px 8px; text-align: center; }}
    .kpi .k-val {{ font-size: 14px; font-weight: 800; }}
    .kpi .k-lbl {{ font-size: 8.5px; color: #6d6a62; text-transform: uppercase; margin-top: 1px; font-weight: 600; }}
    .section {{ margin-bottom: 10px; break-inside: avoid; }}
    .section-title {{
      font-size: 11px; font-weight: 800; text-transform: uppercase; letter-spacing: 0.6px;
      color: #2c3820; border-bottom: 2px solid #81b64c; padding-bottom: 2px; margin: 0 0 7px 0;
    }}
    .exec-box {{ background: #f6f8f2; border: 1px solid #d7e4c5; border-radius: 8px; padding: 9px 11px; font-size: 10.5px; }}
    .mm-banner {{
      background: #fdf0ee; border: 1px solid #f0bfb8; border-left: 4px solid #ca3431;
      border-radius: 7px; padding: 6px 10px; margin-bottom: 10px; color: #8c1e1b; font-size: 10px;
    }}
    .two-col {{ display: grid; grid-template-columns: 1fr 1fr; gap: 9px; }}
    .box-card {{ border-radius: 8px; padding: 9px 11px; border: 1px solid #e2dfd6; }}
    .box-card.strength {{ background: #f2f8ec; border-color: #cde0b6; }}
    .box-card.weakness {{ background: #fdf3f1; border-color: #f2cbc4; }}
    .box-card h3 {{ margin: 0 0 5px 0; font-size: 10.5px; font-weight: 800; }}
    .box-card ul {{ margin: 0; padding-left: 14px; }}
    .box-card li {{ margin-bottom: 3px; font-size: 10px; }}
    table.data {{ width: 100%; border-collapse: collapse; font-size: 9.8px; }}
    table.data th, table.data td {{ padding: 4px 6px; border-bottom: 1px solid #e5e2da; text-align: center; }}
    table.data th {{ background: #f0eee8; font-size: 8.8px; text-transform: uppercase; color: #5a5750; }}
    table.data td:first-child, table.data th:first-child {{ text-align: left; }}
    .bar-row {{ display: grid; grid-template-columns: 155px 1fr 28px; gap: 8px; align-items: center; margin-bottom: 4px; font-size: 9.8px; }}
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
    .moment-head {{ display: flex; align-items: center; gap: 7px; margin-bottom: 4px; }}
    .moment-badge {{ width: 25px; height: 25px; border-radius: 999px; color: #fff; font-weight: 800; font-size: 10.5px; display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0; }}
    .moment-move {{ font-size: 12.5px; font-weight: 800; }}
    .moment-cls {{ font-size: 10px; font-weight: 700; margin-left: 4px; }}
    .moment-eval {{ font-size: 9.2px; color: #67645c; }}
    .drop-pill {{ display: inline-block; margin-left: 4px; padding: 0 5px; border-radius: 4px; background: #fde4e0; color: #b8291d; font-weight: 700; font-size: 8.5px; }}
    .moment-title {{ font-weight: 800; font-size: 10.5px; color: #2b381e; margin-bottom: 3px; }}
    .moment-why {{ margin: 0 0 5px 0; font-size: 9.8px; color: #2a2b27; }}
    .line-box {{ border-radius: 5px; padding: 3px 7px; margin-bottom: 4px; font-size: 9.3px; }}
    .line-box.good {{ background: #edf6e3; border: 1px solid #cce2b2; color: #2e4c11; }}
    .lesson-box {{ padding: 4px 7px; border-radius: 5px; background: #eef6f5; border: 1px solid #c2dfdb; color: #164f4b; font-size: 9.3px; }}
    .plan-item {{ display: flex; align-items: flex-start; gap: 8px; padding: 6px 9px; background: #f6f5f1; border: 1px solid #e2dfd6; border-radius: 7px; margin-bottom: 5px; break-inside: avoid; }}
    .plan-num {{ width: 20px; height: 20px; border-radius: 999px; background: #4f7a24; color: #fff; font-weight: 800; font-size: 10px; display: flex; align-items: center; justify-content: center; flex-shrink: 0; }}
    .plan-txt {{ font-size: 10px; padding-top: 1px; }}
    .footer {{ margin-top: 8px; padding-top: 5px; border-top: 1px solid #dfdcd4; display: flex; justify-content: space-between; font-size: 8.5px; color: #7c7971; break-inside: avoid; }}
    .legend {{ font-size: 8.8px; color: #6b6860; margin-top: 3px; display: flex; gap: 12px; }}
    .lg-dot {{ display: inline-block; width: 8px; height: 8px; border-radius: 999px; margin-right: 4px; vertical-align: middle; }}
  </style>
</head>
<body>
  <div class="hero">
    <div>
      <div class="hero-tag">Chess Review Studio • {'Çoklu Maç Gelişim Raporu' if is_tr else 'Multi-Game Progress Report'}</div>
      <h1>{_esc(getattr(report.coach.headline, lang))}</h1>
      <div class="hero-meta">
        <strong>{_esc(report.username)}</strong> &nbsp;•&nbsp; {report.game_count} {'maç' if is_tr else 'games'}
        &nbsp;•&nbsp; {report.wins}G / {report.draws}B / {report.losses}M ({report.win_rate:.0f}%)
        &nbsp;•&nbsp; {'Derinlik' if is_tr else 'Depth'} {report.depth}
      </div>
    </div>
    <div class="hero-score">
      <div class="val">{report.avg_accuracy:.1f}%</div>
      <div class="lbl">{'Ort. Doğruluk' if is_tr else 'Avg Accuracy'}</div>
    </div>
  </div>

  <div class="kpi-grid">
    <div class="kpi"><div class="k-val" style="color:{delta_color}">{delta_sign}{report.accuracy_delta:.1f}%</div><div class="k-lbl">{'Gelişim Trendi' if is_tr else 'Trend Delta'}</div></div>
    <div class="kpi"><div class="k-val">~{report.avg_estimated_elo}</div><div class="k-lbl">{'Ort. Performans Elo' if is_tr else 'Avg Game Rating'}</div></div>
    <div class="kpi"><div class="k-val" style="color:#ca3431">{report.total_blunders}</div><div class="k-lbl">{'Toplam Kritik Hata' if is_tr else 'Total Blunders'}</div></div>
    <div class="kpi"><div class="k-val" style="color:#1baca6">{report.total_brilliants + report.total_greats}</div><div class="k-lbl">{'Parlak / Harika' if is_tr else 'Brilliant / Great'}</div></div>
  </div>

  {mm_banner}

  <div class="section">
    <h2 class="section-title">{'Genel Gelişim Değerlendirmesi' if is_tr else 'Overall Coaching Assessment'}</h2>
    <div class="exec-box">{_esc(getattr(report.coach.executive_summary, lang))}</div>
  </div>

  <div class="section">
    <h2 class="section-title">{'Doğruluk Trendi (Eski → Yeni)' if is_tr else 'Accuracy Trend (Oldest → Newest)'}</h2>
    {trend_svg}
    <div class="legend">
      <span><span class="lg-dot" style="background:#4f8c26"></span>{'Galibiyet' if is_tr else 'Win'}</span>
      <span><span class="lg-dot" style="background:#7d7971"></span>{'Beraberlik' if is_tr else 'Draw'}</span>
      <span><span class="lg-dot" style="background:#ca3431"></span>{'Mağlubiyet' if is_tr else 'Loss'}</span>
      <span>• {'Kesikli turkuaz çizgi: ortalama doğruluk' if is_tr else 'Dashed teal line: average accuracy'}</span>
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
    <h2 class="section-title">{'Açılış Karnesi' if is_tr else 'Opening Scorecard'}</h2>
    <table class="data">
      <thead><tr><th>{'Açılış' if is_tr else 'Opening'}</th><th>{'Maç' if is_tr else 'Games'}</th><th>G/B/M</th><th>{'Puan%' if is_tr else 'Score%'}</th><th>{'Ort. Doğruluk' if is_tr else 'Avg Acc'}</th><th>??/Maç</th></tr></thead>
      <tbody>{opening_rows}</tbody>
    </table>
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

  <div class="page-break"></div>

  <div class="section">
    <h2 class="section-title">{'4 Haftalık Kişisel Çalışma Programı' if is_tr else '4-Week Personalized Study Plan'}</h2>
    {plan_cards}
  </div>

  <div style="margin-bottom:10px;">
    <h2 class="section-title">{'Set Genelindeki En Öğretici Kırılma Anları' if is_tr else 'Most Instructive Moments Across Batch'} ({len(report.key_moments)})</h2>
    {moments_html}
  </div>

  <div class="footer">
    <span>Chess Review Studio • {report.game_count} {'maç' if is_tr else 'games'} • Stockfish (depth {report.depth}) • Coach: {_esc(report.coach_source)}</span>
    <span>{gen_date}</span>
  </div>
</body>
</html>"""
