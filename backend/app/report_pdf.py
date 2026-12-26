from __future__ import annotations

import html
import os
import shutil
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Optional

from .models import Classification, GameReview, Lang, MoveAnalysis, Side
from .report_content import PhaseStat, PlayerReportAI, _piece_count
from .report_svg import (
    CLASSIFICATION_META,
    render_eval_graph_svg,
    render_move_board_svg,
)

CLASS_LABELS: dict[Lang, dict[Classification, str]] = {
    "tr": {
        "brilliant": "Mükemmel",
        "great": "Harika",
        "best": "En İyi",
        "excellent": "Çok İyi",
        "good": "İyi",
        "book": "Kitap",
        "inaccuracy": "Küçük Hata",
        "mistake": "Basit Hata",
        "miss": "Kaçırılan",
        "blunder": "Kritik Hata",
    },
    "en": {
        "brilliant": "Brilliant",
        "great": "Great",
        "best": "Best",
        "excellent": "Excellent",
        "good": "Good",
        "book": "Book",
        "inaccuracy": "Inaccuracy",
        "mistake": "Mistake",
        "miss": "Miss",
        "blunder": "Blunder",
    },
}

PHASE_LABELS: dict[Lang, dict[str, str]] = {
    "tr": {"opening": "Açılış", "middlegame": "Orta Oyun", "endgame": "Oyun Sonu"},
    "en": {"opening": "Opening", "middlegame": "Middlegame", "endgame": "Endgame"},
}


def _fmt_eval(cp: Optional[int], mate: Optional[int]) -> str:
    if mate is not None:
        return f"#{mate}" if mate > 0 else f"-#{abs(mate)}"
    if cp is None:
        return "0.0"
    p = cp / 100.0
    return f"+{p:.1f}" if p > 0 else f"{p:.1f}"


def _esc(val: str) -> str:
    return html.escape(val or "")


def render_report_html(
    *,
    review: GameReview,
    side: Side,
    lang: Lang,
    report: PlayerReportAI,
    phases: list[PhaseStat],
    selected_moves: list[MoveAnalysis],
    coach_source_label: str,
) -> str:
    is_tr = lang == "tr"
    player_name = review.metadata.white if side == "white" else review.metadata.black
    opp_name = review.metadata.black if side == "white" else review.metadata.white
    player_elo = review.metadata.white_elo if side == "white" else review.metadata.black_elo
    summary = review.summary_white if side == "white" else review.summary_black
    side_label = ("Beyaz" if side == "white" else "Siyah") if is_tr else ("White" if side == "white" else "Black")
    labels = CLASS_LABELS[lang]
    phase_labels = PHASE_LABELS[lang]
    notes_by_ply = {n.ply: n for n in report.move_notes}

    # Classification pills
    order: list[Classification] = [
        "brilliant", "great", "best", "excellent", "good", "book", "inaccuracy", "mistake", "miss", "blunder"
    ]
    cls_chips_html = ""
    for cls in order:
        cnt = summary.counts.get(cls, 0)
        meta = CLASSIFICATION_META[cls]
        opacity = "1" if cnt > 0 else "0.42"
        cls_chips_html += (
            f'<div class="cls-chip" style="opacity:{opacity}">'
            f'<span class="cls-dot" style="background:{meta["bg"]}">{_esc(meta["symbol"])}</span>'
            f'<span class="cls-label">{_esc(labels[cls])}</span>'
            f'<span class="cls-count">{cnt}</span>'
            f"</div>"
        )

    # Phase rows
    phase_rows = ""
    for p in phases:
        acc_text = f"{p.accuracy:.1f}%" if p.move_count > 0 else "—"
        phase_rows += (
            f"<tr>"
            f"<td><strong>{_esc(phase_labels[p.phase])}</strong></td>"
            f"<td>{p.move_count}</td>"
            f"<td><strong>{acc_text}</strong></td>"
            f'<td style="color:#1baca6;font-weight:700">{p.brilliants}</td>'
            f'<td style="color:#d97b1e;font-weight:700">{p.mistakes}</td>'
            f'<td style="color:#ca3431;font-weight:700">{p.blunders}</td>'
            f"</tr>"
        )

    missed_mates = summary.missed_mates or []
    missed_mates_section = ""
    if missed_mates:
        items_html = "".join(
            f'<span class="mm-chip">'
            f'<strong>{mm.move_number}{"..." if mm.side == "black" else "."} {_esc(mm.played_san)}</strong> '
            f'<span class="mm-tag">M#{mm.mate_in}</span>'
            f'{f" → {_esc(mm.best_move_san)}" if mm.best_move_san else ""}'
            f'</span>'
            for mm in missed_mates
        )
        title = (
            f"Kaçırılan Zorunlu Mat Fırsatları ({len(missed_mates)})"
            if is_tr
            else f"Missed Forced Checkmates ({len(missed_mates)})"
        )
        missed_mates_section = (
            f'<div class="mm-banner">'
            f'<div class="mm-title">⚠ {_esc(title)}</div>'
            f'<div class="mm-list">{items_html}</div>'
            f'</div>'
        )

    eval_svg = render_eval_graph_svg(review, side, width=680, height=118)

    # Key moment cards with vector SVG boards
    move_cards_html = ""
    for m in selected_moves:
        meta = CLASSIFICATION_META[m.classification]
        note = notes_by_ply.get(m.ply)
        board_svg = render_move_board_svg(m, side, size=210)
        eval_txt = f"{_fmt_eval(m.eval_before_cp, m.mate_before)} → {_fmt_eval(m.eval_after_cp, m.mate_after)}"
        win_drop_badge = (
            f'<span class="drop-pill">-{m.win_pct_loss:.1f}%</span>'
            if m.win_pct_loss >= 3.0
            else ""
        )
        is_bad = m.classification in ("inaccuracy", "mistake", "miss", "blunder")
        best_line_html = ""
        if is_bad and m.best_move_san and m.best_move_san != m.san:
            lbl = "Önerilen en iyi devam" if is_tr else "Best continuation"
            best_line_html = (
                f'<div class="line-box good">'
                f'<span class="line-lbl">{lbl}:</span> '
                f'<span class="mono">{_esc(" ".join(m.pv_best_san[:5]))}</span>'
                f"</div>"
            )
        reply_html = ""
        if is_bad and m.pv_after_san:
            lbl = "Oynanan hamlenin devamı" if is_tr else "Engine punishment"
            reply_html = (
                f'<div class="line-box bad">'
                f'<span class="line-lbl">{lbl}:</span> '
                f'<span class="mono">{_esc(" ".join(m.pv_after_san[:4]))}</span>'
                f"</div>"
            )

        missed_mate_fact = next((t for t in m.tactics if t.tag == "missed_mate" and t.value_diff), None)
        mm_card_badge = (
            f'<span class="drop-pill">{"M#" + str(missed_mate_fact.value_diff) + " Kaçırıldı" if is_tr else "Missed M#" + str(missed_mate_fact.value_diff)}</span>'
            if missed_mate_fact
            else ""
        )
        phase_key = (
            "opening"
            if m.classification == "book" or m.move_number <= 10
            else "endgame"
            if _piece_count(m.fen_before) <= 10
            else "middlegame"
        )
        ctx_parts = [phase_labels[phase_key]]
        if m.clock:
            ctx_parts.append(f"⏱ {m.clock}")
        ctx_html = f' &nbsp;•&nbsp; {_esc(" • ".join(ctx_parts))}'
        move_cards_html += f"""
        <div class="moment-card" style="border-left: 5px solid {meta['bg']};">
          <div class="board-col">{board_svg}</div>
          <div class="info-col">
            <div class="moment-head">
              <span class="moment-badge" style="background:{meta['bg']}">{_esc(meta['symbol'])}</span>
              <div>
                <div class="moment-move">
                  {m.move_number}{'...' if m.side == 'black' else '.'} {_esc(m.san)}
                  <span class="moment-cls" style="color:{meta['color']}">{_esc(labels[m.classification])}</span>
                  {mm_card_badge}
                </div>
                <div class="moment-eval">
                  <span class="mono">{eval_txt}</span> {win_drop_badge}{ctx_html}
                </div>
              </div>
            </div>
            <div class="moment-title">{_esc(note.title if note else '')}</div>
            <p class="moment-why">{_esc(note.why if note else (m.explanation.tr if is_tr else m.explanation.en))}</p>
            {best_line_html}
            {reply_html}
            <div class="lesson-box">
              <strong>{'Ders' if is_tr else 'Takeaway'}:</strong> {_esc(note.lesson if note else '')}
            </div>
          </div>
        </div>
        """

    strengths_li = "".join(f"<li>{_esc(s)}</li>" for s in report.strengths[:4])
    weaknesses_li = "".join(f"<li>{_esc(w)}</li>" for w in report.weaknesses[:4])
    plan_cards = "".join(
        f'<div class="plan-item"><div class="plan-num">{idx + 1}</div><div class="plan-txt">{_esc(item)}</div></div>'
        for idx, item in enumerate(report.action_plan[:5])
    )
    gen_date = datetime.now().strftime("%d.%m.%Y %H:%M")

    return f"""<!doctype html>
<html lang="{lang}">
<head>
  <meta charset="utf-8" />
  <title>{_esc(report.headline)}</title>
  <style>
    @page {{
      size: A4;
      margin: 12mm 12mm 14mm 12mm;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Inter, Roboto, Helvetica, Arial, sans-serif;
      color: #1f201d;
      background: #ffffff;
      font-size: 11px;
      line-height: 1.48;
      -webkit-print-color-adjust: exact;
      print-color-adjust: exact;
    }}
    .mono {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; }}
    .hero {{
      background: linear-gradient(135deg, #1f2419 0%, #2d3820 100%);
      color: #f4f2ec;
      border-radius: 12px;
      padding: 18px 20px;
      margin-bottom: 12px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 16px;
    }}
    .hero-tag {{
      font-size: 9px;
      letter-spacing: 1.4px;
      text-transform: uppercase;
      color: #a9d971;
      font-weight: 700;
      margin-bottom: 4px;
    }}
    .hero h1 {{
      margin: 0 0 6px 0;
      font-size: 19px;
      line-height: 1.2;
      font-weight: 800;
    }}
    .hero-meta {{
      font-size: 10.5px;
      color: #d6d3c9;
    }}
    .hero-score {{
      text-align: center;
      background: #ffffff;
      color: #1e201b;
      border-radius: 10px;
      padding: 10px 16px;
      min-width: 108px;
    }}
    .hero-score .val {{
      font-size: 26px;
      font-weight: 900;
      line-height: 1.05;
      color: #4f7a24;
    }}
    .hero-score .lbl {{
      font-size: 9px;
      text-transform: uppercase;
      letter-spacing: 0.7px;
      color: #66635c;
      margin-top: 2px;
      font-weight: 700;
    }}
    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      gap: 8px;
      margin-bottom: 12px;
    }}
    .kpi {{
      background: #f6f5f1;
      border: 1px solid #e3e0d8;
      border-radius: 8px;
      padding: 8px 10px;
      text-align: center;
    }}
    .kpi .k-val {{
      font-size: 15px;
      font-weight: 800;
      color: #1f201d;
    }}
    .kpi .k-lbl {{
      font-size: 9px;
      color: #6d6a62;
      text-transform: uppercase;
      margin-top: 2px;
      font-weight: 600;
    }}
    .section {{
      margin-bottom: 12px;
      break-inside: avoid;
    }}
    .section-title {{
      font-size: 12px;
      font-weight: 800;
      text-transform: uppercase;
      letter-spacing: 0.6px;
      color: #2c3820;
      border-bottom: 2px solid #81b64c;
      padding-bottom: 3px;
      margin: 0 0 8px 0;
    }}
    .exec-box {{
      background: #f6f8f2;
      border: 1px solid #d7e4c5;
      border-radius: 8px;
      padding: 10px 12px;
      font-size: 11px;
      color: #242621;
    }}
    .cls-grid {{
      display: grid;
      grid-template-columns: repeat(5, 1fr);
      gap: 6px;
      margin-bottom: 10px;
    }}
    .cls-chip {{
      display: flex;
      align-items: center;
      gap: 6px;
      background: #f6f5f1;
      border: 1px solid #e2dfd6;
      border-radius: 7px;
      padding: 5px 7px;
    }}
    .cls-dot {{
      width: 19px;
      height: 19px;
      border-radius: 999px;
      color: #fff;
      font-size: 9px;
      font-weight: 800;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
    }}
    .cls-label {{ font-size: 9.5px; color: #4e4b45; flex: 1; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
    .cls-count {{ font-weight: 800; font-size: 11.5px; }}
    .two-col {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 10px;
    }}
    .box-card {{
      border-radius: 8px;
      padding: 10px 12px;
      border: 1px solid #e2dfd6;
    }}
    .box-card.strength {{ background: #f2f8ec; border-color: #cde0b6; }}
    .box-card.weakness {{ background: #fdf3f1; border-color: #f2cbc4; }}
    .box-card h3 {{ margin: 0 0 6px 0; font-size: 11px; font-weight: 800; }}
    .box-card ul {{ margin: 0; padding-left: 15px; }}
    .box-card li {{ margin-bottom: 4px; font-size: 10.5px; }}
    table.phases {{
      width: 100%;
      border-collapse: collapse;
      font-size: 10.5px;
    }}
    table.phases th, table.phases td {{
      padding: 5px 8px;
      border-bottom: 1px solid #e5e2da;
      text-align: center;
    }}
    table.phases th {{
      background: #f0eee8;
      font-size: 9.5px;
      text-transform: uppercase;
      color: #5a5750;
    }}
    table.phases td:first-child, table.phases th:first-child {{ text-align: left; }}
    .page-break {{ page-break-before: always; }}
    .moment-card {{
      display: grid;
      grid-template-columns: 204px 1fr;
      gap: 11px;
      background: #faf9f6;
      border: 1px solid #e2dfd6;
      border-radius: 10px;
      padding: 8px 10px;
      margin-bottom: 9px;
      break-inside: avoid;
      align-items: start;
    }}
    .board-col svg {{ display: block; border-radius: 6px; width: 200px; height: 200px; }}
    .moment-head {{
      display: flex;
      align-items: center;
      gap: 8px;
      margin-bottom: 6px;
    }}
    .moment-badge {{
      width: 28px;
      height: 28px;
      border-radius: 999px;
      color: #fff;
      font-weight: 800;
      font-size: 11.5px;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
    }}
    .moment-move {{ font-size: 14px; font-weight: 800; color: #1f201d; }}
    .moment-cls {{ font-size: 11px; font-weight: 700; margin-left: 6px; }}
    .moment-eval {{ font-size: 10px; color: #67645c; margin-top: 1px; }}
    .drop-pill {{
      display: inline-block;
      margin-left: 4px;
      padding: 1px 5px;
      border-radius: 4px;
      background: #fde4e0;
      color: #b8291d;
      font-weight: 700;
      font-size: 9px;
    }}
    .moment-title {{
      font-weight: 800;
      font-size: 11.5px;
      color: #2b381e;
      margin-bottom: 4px;
    }}
    .moment-why {{
      margin: 0 0 7px 0;
      font-size: 10.6px;
      color: #2a2b27;
    }}
    .line-box {{
      border-radius: 6px;
      padding: 4px 8px;
      margin-bottom: 5px;
      font-size: 10px;
    }}
    .line-box.good {{ background: #edf6e3; border: 1px solid #cce2b2; color: #2e4c11; }}
    .line-box.bad {{ background: #fceceb; border: 1px solid #f0c2be; color: #7a211b; }}
    .line-lbl {{ font-weight: 700; }}
    .lesson-box {{
      margin-top: 6px;
      padding: 6px 8px;
      border-radius: 6px;
      background: #eef6f5;
      border: 1px solid #c2dfdb;
      color: #164f4b;
      font-size: 10px;
    }}
    .plan-item {{
      display: flex;
      align-items: flex-start;
      gap: 9px;
      padding: 6px 10px;
      background: #f6f5f1;
      border: 1px solid #e2dfd6;
      border-radius: 8px;
      margin-bottom: 5px;
      break-inside: avoid;
    }}
    .plan-num {{
      width: 22px;
      height: 22px;
      border-radius: 999px;
      background: #4f7a24;
      color: #fff;
      font-weight: 800;
      font-size: 11px;
      display: flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
    }}
    .plan-txt {{ font-size: 10.6px; color: #232420; padding-top: 2px; }}
    .footer {{
      margin-top: 8px;
      padding-top: 5px;
      border-top: 1px solid #dfdcd4;
      display: flex;
      justify-content: space-between;
      font-size: 9px;
      color: #7c7971;
      break-inside: avoid;
    }}
    .legend {{
      font-size: 9.5px;
      color: #6b6860;
      margin-top: 4px;
      display: flex;
      gap: 14px;
      align-items: center;
    }}
    .lg-dot {{ display: inline-block; width: 10px; height: 4px; border-radius: 2px; margin-right: 4px; vertical-align: middle; }}
    .lg-dash {{ display: inline-block; width: 12px; height: 0; border-top: 2px dashed #8b2d86; margin-right: 4px; vertical-align: middle; }}
    .mm-banner {{
      background: #fdf0ee;
      border: 1px solid #f0bfb8;
      border-left: 4px solid #ca3431;
      border-radius: 8px;
      padding: 8px 10px;
      margin-bottom: 10px;
      break-inside: avoid;
    }}
    .mm-title {{ font-size: 10.5px; font-weight: 800; color: #9b1f1c; margin-bottom: 5px; }}
    .mm-list {{ display: flex; flex-wrap: wrap; gap: 6px; }}
    .mm-chip {{
      display: inline-flex;
      align-items: center;
      gap: 4px;
      background: #ffffff;
      border: 1px solid #e8c3bd;
      border-radius: 6px;
      padding: 2px 7px;
      font-size: 9.8px;
      color: #2b2625;
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    }}
    .mm-tag {{
      background: #ca3431;
      color: #fff;
      font-weight: 800;
      padding: 0 4px;
      border-radius: 4px;
      font-size: 9px;
    }}
  </style>
</head>
<body>
  <div class="hero">
    <div>
      <div class="hero-tag">Chess Review Studio • {'Kişisel Koç Raporu' if is_tr else 'Personal Coaching Report'}</div>
      <h1>{_esc(report.headline)}</h1>
      <div class="hero-meta">
        <strong>{_esc(player_name)}</strong> ({side_label}{f', {player_elo}' if player_elo else ''})
        vs {_esc(opp_name)} &nbsp;•&nbsp; {'Sonuç' if is_tr else 'Result'}: <strong>{_esc(review.metadata.result)}</strong>
        {f' &nbsp;•&nbsp; {_esc(review.metadata.opening_eco or "")} {_esc(review.metadata.opening_name)}' if review.metadata.opening_name else ''}
      </div>
    </div>
    <div class="hero-score">
      <div class="val">{summary.accuracy:.1f}%</div>
      <div class="lbl">{'Doğruluk' if is_tr else 'Accuracy'}</div>
    </div>
  </div>

  <div class="kpi-grid">
    <div class="kpi">
      <div class="k-val">~{summary.estimated_elo}</div>
      <div class="k-lbl">{'Performans Elo' if is_tr else 'Game Rating'}</div>
    </div>
    <div class="kpi">
      <div class="k-val">{summary.avg_cp_loss:.1f}</div>
      <div class="k-lbl">{'Ort. CP Kaybı' if is_tr else 'Avg CP Loss'}</div>
    </div>
    <div class="kpi">
      <div class="k-val">{_esc(review.engine_name)}</div>
      <div class="k-lbl">{'Derinlik' if is_tr else 'Depth'} {review.depth}</div>
    </div>
    <div class="kpi">
      <div class="k-val">{_esc(review.metadata.date or gen_date.split(' ')[0])}</div>
      <div class="k-lbl">{'Tarih' if is_tr else 'Date'}</div>
    </div>
  </div>

  <div class="section">
    <h2 class="section-title">{'Genel Koç Değerlendirmesi' if is_tr else 'Coach Summary'}</h2>
    <div class="exec-box">{_esc(report.executive_summary)}</div>
  </div>

  <div class="section">
    <h2 class="section-title">{'Hamle Dağılımı' if is_tr else 'Move Breakdown'}</h2>
    <div class="cls-grid">{cls_chips_html}</div>
    {missed_mates_section}
  </div>

  <div class="section">
    <h2 class="section-title">{'Maç Avantaj Grafiği' if is_tr else 'Evaluation Graph'}</h2>
    {eval_svg}
    <div class="legend">
      <span><span class="lg-dot" style="background:#1baca6"></span>{'Mükemmel' if is_tr else 'Brilliant'}</span>
      <span><span class="lg-dot" style="background:#4b83b8"></span>{'Harika' if is_tr else 'Great'}</span>
      <span><span class="lg-dot" style="background:#d97b1e"></span>{'Basit Hata' if is_tr else 'Mistake'}</span>
      <span><span class="lg-dot" style="background:#ca3431"></span>{'Kritik Hata' if is_tr else 'Blunder'}</span>
    </div>
  </div>

  <div class="section">
    <h2 class="section-title">{'Faz Bazlı Performans' if is_tr else 'Phase Performance'}</h2>
    <table class="phases">
      <thead>
        <tr>
          <th>{'Oyun Fazı' if is_tr else 'Phase'}</th>
          <th>{'Hamle' if is_tr else 'Moves'}</th>
          <th>{'Doğruluk' if is_tr else 'Accuracy'}</th>
          <th>{'Parlak/Harika' if is_tr else 'Brilliant/Great'}</th>
          <th>{'Hata/Kaçırılan' if is_tr else 'Mistake/Miss'}</th>
          <th>{'Kritik Hata' if is_tr else 'Blunder'}</th>
        </tr>
      </thead>
      <tbody>{phase_rows}</tbody>
    </table>
  </div>

  <div class="section two-col">
    <div class="box-card strength">
      <h3>{'✓ Güçlü Yönlerin' if is_tr else '✓ Key Strengths'}</h3>
      <ul>{strengths_li}</ul>
    </div>
    <div class="box-card weakness">
      <h3>{'! Geliştirme Alanların' if is_tr else '! Areas to Improve'}</h3>
      <ul>{weaknesses_li}</ul>
    </div>
  </div>

  <div class="page-break"></div>

  <div style="margin-bottom:12px;">
    <h2 class="section-title">
      {'Kritik Anlar ve Görsel Tahta Analizi' if is_tr else 'Key Moments & Board Diagrams'}
      ({len(selected_moves)})
    </h2>
    <div class="legend" style="margin-bottom:8px;">
      <span><span class="lg-dot" style="background:#ca3431"></span>{'Oynanan hatalı hamle' if is_tr else 'Played mistake/blunder'}</span>
      <span><span class="lg-dot" style="background:#69a32f"></span>{'En iyi hamle (Stockfish)' if is_tr else 'Best move (Stockfish)'}</span>
      <span><span class="lg-dash"></span>{'Rakibin cezalandıran cevabı' if is_tr else 'Opponent punishing reply'}</span>
      <span>• {'Oyuncu perspektifinden' if is_tr else 'Player perspective'}</span>
    </div>
    {move_cards_html}
  </div>

  <div class="section">
    <h2 class="section-title">{'Kişisel Çalışma Planı' if is_tr else 'Personalized Action Plan'}</h2>
    {plan_cards}
  </div>

  <div class="footer">
    <span>Chess Review Studio • {_esc(review.engine_name)} (depth {review.depth}) • Coach: {_esc(coach_source_label)}</span>
    <span>{gen_date}</span>
  </div>
</body>
</html>"""


def _find_chrome_binary() -> Optional[str]:
    env_chrome = os.getenv("CHROME_PATH", "").strip()
    if env_chrome and Path(env_chrome).exists():
        return env_chrome
    candidates = [
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
        "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
    ]
    for c in candidates:
        if Path(c).exists():
            return c
    for name in ("google-chrome", "chromium", "chromium-browser"):
        found = shutil.which(name)
        if found:
            return found
    return None


def render_html_to_pdf(html_content: str) -> bytes:
    """Convert rich HTML+SVG report to PDF bytes via headless Chrome."""
    chrome = _find_chrome_binary()
    if not chrome:
        raise RuntimeError(
            "Headless Chrome/Chromium not found for PDF export. Set CHROME_PATH or install Google Chrome."
        )

    with tempfile.TemporaryDirectory(prefix="chess_report_") as tmpdir:
        html_path = Path(tmpdir) / "report.html"
        pdf_path = Path(tmpdir) / "report.pdf"
        html_path.write_text(html_content, encoding="utf-8")

        cmd = [
            chrome,
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            "--no-pdf-header-footer",
            f"--print-to-pdf={pdf_path}",
            html_path.resolve().as_uri(),
        ]
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=45,
            check=False,
        )
        if proc.returncode != 0 or not pdf_path.exists() or pdf_path.stat().st_size == 0:
            raise RuntimeError(
                f"Chrome PDF generation failed (code {proc.returncode}): {proc.stderr[:400]}"
            )
        return pdf_path.read_bytes()
