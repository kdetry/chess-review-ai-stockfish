from __future__ import annotations

import io
import re
from datetime import datetime, timezone
from typing import Callable, Optional

import chess
import chess.engine
import chess.pgn

from .cache import compute_game_id
from .classifier import (
    classify_move,
    cp_to_win_pct,
    move_accuracy_from_loss,
    summarize_side,
)
from .coach_text import build_rule_explanation, build_rule_overview
from .config import Settings
from .gemini_coach import enrich_review_with_gemini
from .models import (
    EngineLine,
    GameMetadata,
    GameReview,
    MissedMateItem,
    MoveAnalysis,
)
from .openings import OpeningBook
from .tactics import PIECE_LETTER, detect_tactics, is_piece_sacrifice

ProgressCallback = Callable[[dict], None]

_CLK_RE = re.compile(r"\[%clk\s+([0-9:.]+)\]")


def _extract_clock(comment: str) -> Optional[str]:
    if not comment:
        return None
    m = _CLK_RE.search(comment)
    return m.group(1) if m else None


def _parse_int_header(val: str) -> Optional[int]:
    try:
        n = int(val)
        return n if n > 0 else None
    except Exception:
        return None


def _pv_to_san(board: chess.Board, pv_moves: list[chess.Move], limit: int = 6) -> list[str]:
    sim = board.copy(stack=False)
    sans: list[str] = []
    for mv in pv_moves[:limit]:
        if mv not in sim.legal_moves:
            break
        sans.append(sim.san(mv))
        sim.push(mv)
    return sans


def _per_move_time_cap(depth: int) -> float:
    if depth <= 10:
        return 0.15
    if depth <= 12:
        return 0.28
    if depth <= 15:
        return 0.65
    return 1.35


def _analyze_position(
    engine: chess.engine.SimpleEngine,
    board: chess.Board,
    depth: int,
    multipv: int = 2,
    time_cap: Optional[float] = None,
) -> list[EngineLine]:
    if board.is_game_over():
        if board.is_checkmate():
            win_w = 0.0 if board.turn == chess.WHITE else 100.0
            mate_w = -1 if board.turn == chess.WHITE else 1
            return [EngineLine(eval_cp=None, mate=mate_w, win_pct_white=win_w)]
        return [EngineLine(eval_cp=0, mate=None, win_pct_white=50.0)]

    limit = (
        chess.engine.Limit(depth=depth, time=time_cap)
        if time_cap is not None
        else chess.engine.Limit(depth=depth, time=_per_move_time_cap(depth))
    )
    info_list = engine.analyse(
        board,
        limit,
        multipv=multipv,
    )
    if not isinstance(info_list, list):
        info_list = [info_list]

    lines: list[EngineLine] = []
    for info in info_list:
        score = info.get("score")
        if score is None:
            continue
        w_score = score.white()
        mate_val: Optional[int] = None
        cp_val: Optional[int] = None
        if w_score.is_mate():
            mate_val = w_score.mate()
        else:
            cp_val = w_score.score(mate_score=10000)
        pv_moves: list[chess.Move] = list(info.get("pv", []))
        lines.append(
            EngineLine(
                uci_moves=[m.uci() for m in pv_moves[:8]],
                san_moves=_pv_to_san(board, pv_moves, limit=6),
                eval_cp=cp_val,
                mate=mate_val,
                win_pct_white=cp_to_win_pct(cp_val, mate_val),
            )
        )
    if not lines:
        lines.append(EngineLine(eval_cp=0, mate=None, win_pct_white=50.0))
    return lines


def parse_pgn_game(pgn_text: str) -> chess.pgn.Game:
    cleaned = pgn_text.strip()
    if not cleaned:
        raise ValueError("PGN is empty.")
    game = chess.pgn.read_game(io.StringIO(cleaned))
    if game is None:
        raise ValueError("Could not parse PGN.")
    if len(list(game.mainline_moves())) == 0:
        raise ValueError("PGN contains no moves.")
    return game


def _win_for_side(win_white: float, side: str) -> float:
    return win_white if side == "white" else 100.0 - win_white


def _mate_for_side(mate_white: Optional[int], side: str) -> Optional[int]:
    if mate_white is None:
        return None
    return mate_white if side == "white" else -mate_white


def _cp_loss(
    best_cp: Optional[int],
    best_mate: Optional[int],
    after_cp: Optional[int],
    after_mate: Optional[int],
    side: str,
) -> float:
    def to_scalar(cp: Optional[int], mate: Optional[int]) -> float:
        if mate is not None:
            s = 1000.0 if mate > 0 else -1000.0
            return s if side == "white" else -s
        val = float(cp or 0)
        return max(-1000.0, min(1000.0, val if side == "white" else -val))

    return max(0.0, to_scalar(best_cp, best_mate) - to_scalar(after_cp, after_mate))


def analyze_game(
    *,
    pgn_text: str,
    settings: Settings,
    depth: Optional[int] = None,
    use_gemini: bool = True,
    source: str = "pgn",
    game_url: Optional[str] = None,
    opening_book: Optional[OpeningBook] = None,
    on_progress: Optional[ProgressCallback] = None,
) -> GameReview:
    if not settings.stockfish_path:
        raise RuntimeError(
            "Stockfish binary not found. Install with 'brew install stockfish' or set STOCKFISH_PATH."
        )

    eff_depth = max(8, min(22, depth or settings.default_depth))
    game = parse_pgn_game(pgn_text)
    book = opening_book or OpeningBook()

    headers = game.headers
    initial_board = game.board()
    initial_fen = initial_board.fen()

    nodes = list(game.mainline())
    total_plies = len(nodes)

    if on_progress:
        on_progress(
            {
                "stage": "engine_start",
                "current": 0,
                "total": total_plies + 1,
                "percent": 2,
            }
        )

    # Pre-build boards for each position index 0..total_plies
    boards: list[chess.Board] = [initial_board.copy()]
    uci_history: list[str] = []
    book_hits: list[Optional[tuple[str, str]]] = [None]

    tmp_board = initial_board.copy()
    last_opening: Optional[tuple[str, str]] = None
    in_opening = initial_fen == chess.STARTING_FEN

    for node in nodes:
        mv = node.move
        uci_history.append(mv.uci())
        tmp_board.push(mv)
        boards.append(tmp_board.copy())
        if in_opening:
            hit = book.lookup(tmp_board.fen(), uci_history)
            if hit:
                book_hits.append(hit)
                last_opening = hit
            else:
                book_hits.append(None)
                if len(uci_history) > 10:
                    in_opening = False
        else:
            book_hits.append(None)

    # Evaluate every unique position ONCE (0..total_plies) using MultiPV=2
    position_lines: list[list[EngineLine]] = []
    engine_name = "Stockfish"

    with chess.engine.SimpleEngine.popen_uci(settings.stockfish_path) as engine:
        engine_name = engine.id.get("name", "Stockfish")
        try:
            engine.configure(
                {
                    "Threads": settings.stockfish_threads,
                    "Hash": settings.stockfish_hash_mb,
                }
            )
        except Exception:
            pass

        for idx, b in enumerate(boards):
            # Known opening/starting positions only need a light quick eval so analysis feels snappy
            is_opening_pos = idx == 0 or (
                idx < len(book_hits) and book_hits[idx] is not None
            )
            if is_opening_pos:
                lines = _analyze_position(
                    engine,
                    b,
                    min(eff_depth, 10),
                    multipv=2,
                    time_cap=0.10,
                )
            else:
                lines = _analyze_position(engine, b, eff_depth, multipv=2)
            position_lines.append(lines)
            if on_progress:
                pct = int(5 + ((idx + 1) / (total_plies + 1)) * 75)
                on_progress(
                    {
                        "stage": "evaluating",
                        "current": idx + 1,
                        "total": total_plies + 1,
                        "percent": min(82, pct),
                    }
                )

    if on_progress:
        on_progress(
            {
                "stage": "classifying",
                "current": total_plies,
                "total": total_plies,
                "percent": 85,
            }
        )

    moves_analysis: list[MoveAnalysis] = []
    w_accs: list[float] = []
    b_accs: list[float] = []
    w_cps: list[float] = []
    b_cps: list[float] = []
    w_classes = []
    b_classes = []
    w_missed_mates: list[MissedMateItem] = []
    b_missed_mates: list[MissedMateItem] = []

    prev_move_was_mistake = False

    for i, node in enumerate(nodes):
        ply = i + 1
        board_before = boards[i]
        board_after = boards[i + 1]
        move = node.move
        side = "white" if board_before.turn == chess.WHITE else "black"
        move_number = board_before.fullmove_number
        san = board_before.san(move)
        uci = move.uci()
        moved_piece = board_before.piece_at(move.from_square)
        captured_piece = board_before.piece_at(move.to_square)
        piece_code = PIECE_LETTER[moved_piece.piece_type] if moved_piece else "P"
        captured_code: Optional[str] = None
        if board_before.is_en_passant(move):
            captured_code = "P"
        elif captured_piece:
            captured_code = PIECE_LETTER[captured_piece.piece_type]

        lines_before = position_lines[i]
        lines_after = position_lines[i + 1]
        best_line = lines_before[0]
        second_line = lines_before[1] if len(lines_before) > 1 else None
        after_line = lines_after[0]

        best_uci = best_line.uci_moves[0] if best_line.uci_moves else None
        best_san = best_line.san_moves[0] if best_line.san_moves else None
        best_from = best_uci[:2] if best_uci else None
        best_to = best_uci[2:4] if best_uci else None
        second_best_san = second_line.san_moves[0] if (second_line and second_line.san_moves) else None

        is_best_move = bool(best_uci and uci == best_uci)
        win_best_mover = _win_for_side(best_line.win_pct_white, side)
        win_after_mover = _win_for_side(after_line.win_pct_white, side)
        # If player literally played the top engine move, use after_line cleanly to avoid horizon jitter
        if is_best_move:
            win_after_mover = max(win_after_mover, win_best_mover - 0.1)

        second_win_mover = (
            _win_for_side(second_line.win_pct_white, side) if second_line else None
        )

        opening_hit = book_hits[i + 1]
        is_book = opening_hit is not None

        sac = False
        if not is_book and not board_after.is_checkmate():
            sac = is_piece_sacrifice(board_before, move, board_after, after_line.uci_moves)

        mate_before_mover = _mate_for_side(best_line.mate, side)
        mate_after_mover = _mate_for_side(after_line.mate, side)

        classification, win_loss = classify_move(
            is_book=is_book,
            is_best_move=is_best_move,
            is_checkmate=board_after.is_checkmate(),
            is_sacrifice=sac,
            win_pct_best_mover=win_best_mover,
            win_pct_after_mover=win_after_mover,
            second_best_win_pct_mover=second_win_mover,
            prev_move_was_mistake=prev_move_was_mistake,
            mate_before_mover=mate_before_mover,
            mate_after_mover=mate_after_mover,
        )

        acc = 100.0 if classification == "book" else move_accuracy_from_loss(win_loss)
        cp_loss = (
            0.0
            if (is_book or is_best_move)
            else _cp_loss(
                best_line.eval_cp,
                best_line.mate,
                after_line.eval_cp,
                after_line.mate,
                side,
            )
        )

        tactics = detect_tactics(
            board_before=board_before,
            move=move,
            board_after=board_after,
            classification=classification,
            mate_before=best_line.mate,
            mate_after=after_line.mate,
            pv_best_uci=best_line.uci_moves,
            pv_after_uci=after_line.uci_moves,
            win_pct_loss=win_loss,
        )

        explanation = build_rule_explanation(
            classification=classification,
            san=san,
            best_move_san=best_san,
            pv_after_san=after_line.san_moves,
            win_pct_loss=win_loss,
            opening_name=opening_hit[1] if opening_hit else None,
            tactics=tactics,
        )

        missed_mate_now = (
            not is_book
            and not board_after.is_checkmate()
            and mate_before_mover is not None
            and mate_before_mover > 0
            and (mate_after_mover is None or mate_after_mover <= 0)
        )

        is_key = (
            missed_mate_now
            or classification in ("brilliant", "great", "miss", "blunder")
            or (classification == "mistake" and win_loss >= 14.0)
        )

        mv_obj = MoveAnalysis(
            ply=ply,
            move_number=move_number,
            side=side,
            san=san,
            uci=uci,
            from_square=chess.square_name(move.from_square),
            to_square=chess.square_name(move.to_square),
            piece=piece_code,
            captured=captured_code,
            is_check=board_after.is_check(),
            is_checkmate=board_after.is_checkmate(),
            fen_before=board_before.fen(),
            fen_after=board_after.fen(),
            eval_before_cp=best_line.eval_cp,
            mate_before=best_line.mate,
            eval_after_cp=after_line.eval_cp,
            mate_after=after_line.mate,
            win_pct_before_white=round(best_line.win_pct_white, 2),
            win_pct_after_white=round(after_line.win_pct_white, 2),
            win_pct_loss=win_loss,
            accuracy=round(acc, 1),
            classification=classification,
            best_move_uci=best_uci,
            best_move_san=best_san,
            best_move_from=best_from,
            best_move_to=best_to,
            second_best_move_san=second_best_san,
            pv_best_uci=best_line.uci_moves[:6],
            pv_best_san=best_line.san_moves[:6],
            pv_after_uci=after_line.uci_moves[:6],
            pv_after_san=after_line.san_moves[:6],
            opening_name=opening_hit[1] if opening_hit else None,
            opening_eco=opening_hit[0] if opening_hit else None,
            tactics=tactics,
            explanation=explanation,
            coach_source="rule",
            is_key_moment=is_key,
            clock=_extract_clock(node.comment or ""),
        )
        moves_analysis.append(mv_obj)

        if side == "white":
            w_classes.append(classification)
            if classification != "book":
                w_accs.append(acc)
                w_cps.append(cp_loss)
            if missed_mate_now and mate_before_mover is not None:
                w_missed_mates.append(
                    MissedMateItem(
                        ply=ply,
                        move_number=move_number,
                        side=side,
                        played_san=san,
                        mate_in=mate_before_mover,
                        best_move_san=best_san,
                        pv_best_san=best_line.san_moves[:5],
                    )
                )
        else:
            b_classes.append(classification)
            if classification != "book":
                b_accs.append(acc)
                b_cps.append(cp_loss)
            if missed_mate_now and mate_before_mover is not None:
                b_missed_mates.append(
                    MissedMateItem(
                        ply=ply,
                        move_number=move_number,
                        side=side,
                        played_san=san,
                        mate_in=mate_before_mover,
                        best_move_san=best_san,
                        pv_best_san=best_line.san_moves[:5],
                    )
                )

        prev_move_was_mistake = classification in ("mistake", "blunder")

    white_elo = _parse_int_header(headers.get("WhiteElo", ""))
    black_elo = _parse_int_header(headers.get("BlackElo", ""))

    summary_white = summarize_side(w_accs, w_cps, w_classes, opponent_elo=black_elo)
    summary_white.missed_mates = w_missed_mates
    summary_black = summarize_side(b_accs, b_cps, b_classes, opponent_elo=white_elo)
    summary_black.missed_mates = b_missed_mates

    opening_eco = headers.get("ECO") or (last_opening[0] if last_opening else None)
    opening_name = last_opening[1] if last_opening else headers.get("Opening") or None

    metadata = GameMetadata(
        event=headers.get("Event", ""),
        site=headers.get("Site", ""),
        date=headers.get("Date", ""),
        white=headers.get("White", "White"),
        black=headers.get("Black", "Black"),
        white_elo=white_elo,
        black_elo=black_elo,
        result=headers.get("Result", "*"),
        time_control=headers.get("TimeControl", ""),
        termination=headers.get("Termination", ""),
        url=game_url or headers.get("Link") or None,
        opening_eco=opening_eco,
        opening_name=opening_name,
        source="chesscom" if source == "chesscom" else "pgn",
    )

    overview = build_rule_overview(
        white_name=metadata.white,
        black_name=metadata.black,
        white_acc=summary_white.accuracy,
        black_acc=summary_black.accuracy,
        white_counts=summary_white.counts,
        black_counts=summary_black.counts,
        opening_name=metadata.opening_name,
        result=metadata.result,
    )
    overview_source = "rule"
    gemini_used = False
    gemini_model_used: Optional[str] = None

    if use_gemini and settings.gemini_enabled:
        if on_progress:
            on_progress({"stage": "gemini", "current": 0, "total": 1, "percent": 92})
        g_overview, ok, used_model = enrich_review_with_gemini(
            settings=settings,
            metadata=metadata,
            summary_white=summary_white,
            summary_black=summary_black,
            moves=moves_analysis,
        )
        if ok and g_overview:
            overview = g_overview
            overview_source = "gemini"
            gemini_used = True
            gemini_model_used = used_model

    key_plies = [m.ply for m in moves_analysis if m.is_key_moment]

    if on_progress:
        on_progress({"stage": "done", "current": total_plies, "total": total_plies, "percent": 100})

    return GameReview(
        game_id=compute_game_id(pgn_text, eff_depth),
        metadata=metadata,
        depth=eff_depth,
        engine_name=engine_name,
        initial_fen=initial_fen,
        pgn=pgn_text.strip(),
        summary_white=summary_white,
        summary_black=summary_black,
        coach_overview=overview,
        coach_overview_source=overview_source,
        moves=moves_analysis,
        key_moment_plies=key_plies,
        gemini_used=gemini_used,
        gemini_model=gemini_model_used if gemini_used else None,
        analyzed_at=datetime.now(timezone.utc).isoformat(),
    )
