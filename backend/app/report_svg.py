from __future__ import annotations

import html
import re

import chess
import chess.svg

from .models import Classification, GameReview, MoveAnalysis, Side

CLASSIFICATION_META: dict[Classification, dict[str, str]] = {
    "brilliant": {"symbol": "!!", "bg": "#1baca6", "color": "#117a76", "arrow": "#1baca6", "highlight": "#26c2a366"},
    "great": {"symbol": "!", "bg": "#4b83b8", "color": "#2f5f8f", "arrow": "#4b83b8", "highlight": "#5c8bb066"},
    "best": {"symbol": "★", "bg": "#76a842", "color": "#4f7a24", "arrow": "#76a842", "highlight": "#81b64c60"},
    "excellent": {"symbol": "✓", "bg": "#86ab41", "color": "#5d7d23", "arrow": "#86ab41", "highlight": "#96bc4b55"},
    "good": {"symbol": "●", "bg": "#7c9672", "color": "#556e4c", "arrow": "#7c9672", "highlight": "#96af8b44"},
    "book": {"symbol": "B", "bg": "#a88865", "color": "#7a5f42", "arrow": "#a88865", "highlight": "#c9a67655"},
    "inaccuracy": {"symbol": "?!", "bg": "#e0ad1b", "color": "#9f7505", "arrow": "#e0ad1b", "highlight": "#f7c63166"},
    "mistake": {"symbol": "?", "bg": "#d97b1e", "color": "#a85609", "arrow": "#d97b1e", "highlight": "#e58f2a70"},
    "miss": {"symbol": "✗", "bg": "#db5039", "color": "#a32e1c", "arrow": "#db5039", "highlight": "#ee6a5070"},
    "blunder": {"symbol": "??", "bg": "#ca3431", "color": "#9b1f1c", "arrow": "#fa412d", "highlight": "#fa412d78"},
}

CHESSCOM_BOARD_COLORS = {
    "square light": "#eeeed2",
    "square dark": "#769656",
    "margin": "#2c2b27",
    "coord": "#e8e6e1",
}


def _dashed_arrow_svg_fragment(
    uci_move: str,
    flipped: bool,
    color: str = "#8b2d86",
    marker_id: str = "opp-reply-arrow",
) -> str:
    """Draw a crisp dashed arrow representing the opponent's punishing reply inside python-chess SVG."""
    if not uci_move or len(uci_move) < 4:
        return ""
    try:
        f_sq = chess.parse_square(uci_move[:2])
        t_sq = chess.parse_square(uci_move[2:4])
    except Exception:
        return ""
    if f_sq == t_sq:
        return ""

    margin = 15.0
    sq_size = 45.0

    def center(sq: chess.Square) -> tuple[float, float]:
        fi = chess.square_file(sq)
        ri = chess.square_rank(sq)
        col = (7 - fi) if flipped else fi
        row = ri if flipped else (7 - ri)
        return margin + (col + 0.5) * sq_size, margin + (row + 0.5) * sq_size

    x1, y1 = center(f_sq)
    x2, y2 = center(t_sq)
    dx, dy = x2 - x1, y2 - y1
    dist = (dx * dx + dy * dy) ** 0.5
    if dist < 1.0:
        return ""
    ux, uy = dx / dist, dy / dist
    # Trim tip slightly so arrowhead sits cleanly on the target piece center
    x1s, y1s = x1 + ux * 10.0, y1 + uy * 10.0
    x2s, y2s = x2 - ux * 10.0, y2 - uy * 10.0

    return (
        f'<defs>'
        f'<marker id="{marker_id}" markerWidth="5" markerHeight="5" refX="2.8" refY="2.5" orient="auto">'
        f'<path d="M0,0 L5,2.5 L0,5 Z" fill="{color}" />'
        f'</marker>'
        f'</defs>'
        f'<line x1="{x1s:.1f}" y1="{y1s:.1f}" x2="{x2s:.1f}" y2="{y2s:.1f}" '
        f'stroke="{color}" stroke-width="5.2" stroke-linecap="round" '
        f'stroke-dasharray="9 7" opacity="0.92" marker-end="url(#{marker_id})" />'
    )


def _badge_svg_fragment(to_square_name: str, flipped: bool, cls: Classification) -> str:
    """Place a crisp circular classification badge on the top-right corner of to_square inside python-chess SVG."""
    sq = chess.parse_square(to_square_name)
    file_idx = chess.square_file(sq)  # 0..7
    rank_idx = chess.square_rank(sq)  # 0..7
    col = (7 - file_idx) if flipped else file_idx
    row = rank_idx if flipped else (7 - rank_idx)

    # python-chess default viewBox is 0 0 390 390 with 15px margin and 45px squares
    margin = 15.0
    sq_size = 45.0
    cx = margin + (col + 1) * sq_size - 7.0
    cy = margin + row * sq_size + 7.0

    meta = CLASSIFICATION_META[cls]
    sym = html.escape(meta["symbol"])
    bg = meta["bg"]
    font_size = 11 if len(meta["symbol"]) == 2 else 13
    return (
        f'<g class="move-badge">'
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="13.5" fill="{bg}" stroke="#ffffff" stroke-width="2.2" />'
        f'<text x="{cx:.1f}" y="{cy + 4.3:.1f}" text-anchor="middle" '
        f'font-family="Inter, Arial, sans-serif" font-weight="800" font-size="{font_size}" fill="#ffffff">{sym}</text>'
        f"</g>"
    )


def render_move_board_svg(move: MoveAnalysis, perspective: Side, size: int = 230) -> str:
    """Render a vector board SVG showing the position before the move, played move arrow, best move arrow, and badge."""
    board = chess.Board(move.fen_before)
    flipped = perspective == "black"
    cls = move.classification
    meta = CLASSIFICATION_META[cls]
    is_error = cls in ("inaccuracy", "mistake", "miss", "blunder")

    from_sq = chess.parse_square(move.from_square)
    to_sq = chess.parse_square(move.to_square)

    fill: dict[chess.Square, str] = {
        from_sq: meta["highlight"],
        to_sq: meta["highlight"],
    }
    arrows: list[chess.svg.Arrow] = [
        chess.svg.Arrow(from_sq, to_sq, color=meta["arrow"]),
    ]

    if is_error and move.best_move_from and move.best_move_to and move.best_move_uci != move.uci:
        b_from = chess.parse_square(move.best_move_from)
        b_to = chess.parse_square(move.best_move_to)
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
    if cls in ("mistake", "blunder") and move.pv_after_uci:
        overlay += _dashed_arrow_svg_fragment(
            move.pv_after_uci[0],
            flipped,
            marker_id=f"opp-{move.ply}",
        )
    overlay += _badge_svg_fragment(move.to_square, flipped, cls)
    svg = re.sub(r"</svg>\s*$", f"{overlay}</svg>", svg)
    return svg


def render_eval_graph_svg(
    review: GameReview,
    perspective: Side,
    width: int = 680,
    height: int = 120,
) -> str:
    moves = review.moves
    if not moves:
        return ""
    pad_x, pad_y = 10.0, 10.0
    inner_w = width - pad_x * 2
    inner_h = height - pad_y * 2
    total = len(moves)

    def x_for(ply: int) -> float:
        return pad_x + (ply / total) * inner_w

    def y_for(win_white: float) -> float:
        val = max(0.0, min(100.0, win_white))
        return pad_y + (1.0 - val / 100.0) * inner_h

    pts = [(0, moves[0].win_pct_before_white)] + [
        (m.ply, m.win_pct_after_white) for m in moves
    ]
    line_d = " ".join(
        f"{'M' if i == 0 else 'L'} {x_for(p):.1f} {y_for(w):.1f}"
        for i, (p, w) in enumerate(pts)
    )
    area_d = f"{line_d} L {x_for(total):.1f} {y_for(0):.1f} L {x_for(0):.1f} {y_for(0):.1f} Z"
    mid_y = y_for(50.0)

    dots = []
    for m in moves:
        if m.side != perspective:
            continue
        if m.classification not in ("brilliant", "great", "miss", "mistake", "blunder"):
            continue
        bg = CLASSIFICATION_META[m.classification]["bg"]
        dots.append(
            f'<circle cx="{x_for(m.ply):.1f}" cy="{y_for(m.win_pct_after_white):.1f}" '
            f'r="3.8" fill="{bg}" stroke="#ffffff" stroke-width="1.2" />'
        )

    return (
        f'<svg viewBox="0 0 {width} {height}" width="100%" height="{height}" '
        f'xmlns="http://www.w3.org/2000/svg" style="display:block;border-radius:8px;overflow:hidden;">'
        f'<rect x="0" y="0" width="{width}" height="{height}" fill="#2f2d28" />'
        f'<path d="{area_d}" fill="#f1efe9" />'
        f'<line x1="0" y1="{mid_y:.1f}" x2="{width}" y2="{mid_y:.1f}" '
        f'stroke="#7a766d" stroke-dasharray="4 3" stroke-width="1" />'
        f'<path d="{line_d}" fill="none" stroke="#524f47" stroke-width="1.6" />'
        f'{"".join(dots)}'
        f"</svg>"
    )
