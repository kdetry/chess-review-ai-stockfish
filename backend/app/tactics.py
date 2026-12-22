from __future__ import annotations

from typing import Optional

import chess

from .models import TacticFact

PIECE_VALUES: dict[int, int] = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
    chess.KING: 100,
}

PIECE_LETTER: dict[int, str] = {
    chess.PAWN: "P",
    chess.KNIGHT: "N",
    chess.BISHOP: "B",
    chess.ROOK: "R",
    chess.QUEEN: "Q",
    chess.KING: "K",
}


def material_score(board: chess.Board, color: chess.Color) -> int:
    total = 0
    for pt in (chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
        total += len(board.pieces(pt, color)) * PIECE_VALUES[pt]
    return total


def material_diff(board: chess.Board, color: chess.Color) -> int:
    return material_score(board, color) - material_score(board, not color)


def _is_hanging(board: chess.Board, square: chess.Square) -> bool:
    piece = board.piece_at(square)
    if not piece or piece.piece_type == chess.KING:
        return False
    attacker_color = not piece.color
    attackers = board.attackers(attacker_color, square)
    if not attackers:
        return False
    defenders = board.attackers(piece.color, square)
    if not defenders:
        return True
    min_attacker_val = min(
        PIECE_VALUES.get(board.piece_at(sq).piece_type, 9)
        for sq in attackers
        if board.piece_at(sq) is not None
    )
    return min_attacker_val < PIECE_VALUES[piece.piece_type]


def is_piece_sacrifice(
    board_before: chess.Board,
    move: chess.Move,
    board_after: chess.Board,
    pv_after_uci: list[str],
) -> bool:
    """Detect a genuine active sacrifice on move.to_square (avoids false positives on hanging/trapped pieces elsewhere)."""
    moved_piece = board_before.piece_at(move.from_square)
    if not moved_piece or moved_piece.piece_type in (chess.PAWN, chess.KING):
        return False

    mover_color = board_before.turn
    enemy_color = not mover_color
    piece_val = PIECE_VALUES[moved_piece.piece_type]

    # Moving a piece that was already attacked away from danger only counts if it lands on a new sacrificed square
    # and the opponent actually captures it (or gains >=2 material on that square)
    cap_piece = board_before.piece_at(move.to_square)
    captured_val = PIECE_VALUES[cap_piece.piece_type] if cap_piece else 0

    dest_attackers = board_after.attackers(enemy_color, move.to_square)
    if not dest_attackers:
        return False

    min_att_val = min(
        PIECE_VALUES[board_after.piece_at(sq).piece_type]
        for sq in dest_attackers
        if board_after.piece_at(sq)
    )
    dest_defenders = board_after.attackers(mover_color, move.to_square)

    # True sacrifice condition on the moved piece itself:
    # 1) Undefended piece worth more than what it captured (net >= 2), OR
    # 2) Attacked by a lower-value piece (e.g. pawn/knight takes rook/queen) with net >= 2 offer
    net_offer = piece_val - captured_val
    is_offered = net_offer >= 2 and (not dest_defenders or min_att_val < piece_val)
    if not is_offered:
        return False

    # Avoid marking simple opening recaptures or leaving an already-hanging pawn/piece as "brilliant"
    # Verify the opponent's best reply (pv_after_uci[0]) actually accepts the sacrifice OR
    # the move is a genuine knight/bishop/rook/queen offer with tactical threat (check or attack on >=3 piece)
    if pv_after_uci:
        try:
            opp_mv = chess.Move.from_uci(pv_after_uci[0])
            if opp_mv.to_square == move.to_square:
                return True
        except Exception:
            pass

    if board_after.is_check():
        return True

    return False


def detect_fork(board: chess.Board, square: chess.Square) -> Optional[TacticFact]:
    piece = board.piece_at(square)
    if not piece or piece.piece_type == chess.KING:
        return None
    enemy_color = not piece.color
    valuable_targets: list[tuple[int, str]] = []
    for target_sq in board.attacks(square):
        target = board.piece_at(target_sq)
        if not target or target.color != enemy_color:
            continue
        t_val = PIECE_VALUES[target.piece_type]
        if target.piece_type == chess.KING or (
            t_val >= 5 or _is_hanging(board, target_sq)
        ):
            if t_val >= PIECE_VALUES[piece.piece_type] or target.piece_type == chess.KING or _is_hanging(board, target_sq):
                valuable_targets.append((t_val, f"{PIECE_LETTER[target.piece_type]}@{chess.square_name(target_sq)}"))
    if len(valuable_targets) >= 2:
        valuable_targets.sort(key=lambda x: -x[0])
        return TacticFact(
            tag="fork",
            piece=PIECE_LETTER[piece.piece_type],
            square=chess.square_name(square),
            targets=[t[1] for t in valuable_targets[:3]],
        )
    return None


def detect_pin(board_after: chess.Board, mover_color: chess.Color) -> Optional[TacticFact]:
    enemy_color = not mover_color
    enemy_king = board_after.king(enemy_color)
    if enemy_king is None:
        return None
    for sq in chess.SQUARES:
        p = board_after.piece_at(sq)
        if p and p.color == enemy_color and p.piece_type in (
            chess.QUEEN,
            chess.ROOK,
            chess.BISHOP,
            chess.KNIGHT,
        ):
            if board_after.is_pinned(enemy_color, sq):
                return TacticFact(
                    tag="pin",
                    piece=PIECE_LETTER[p.piece_type],
                    square=chess.square_name(sq),
                )
    return None


def detect_tactics(
    board_before: chess.Board,
    move: chess.Move,
    board_after: chess.Board,
    classification: str,
    mate_before: Optional[int],
    mate_after: Optional[int],
    pv_best_uci: list[str],
    pv_after_uci: list[str],
    win_pct_loss: float,
) -> list[TacticFact]:
    facts: list[TacticFact] = []
    mover_color = board_before.turn
    mover_is_white = mover_color == chess.WHITE

    # Normalize mate sign from mover's perspective
    mb = mate_before if mover_is_white else (-mate_before if mate_before is not None else None)
    ma = mate_after if mover_is_white else (-mate_after if mate_after is not None else None)

    if board_after.is_checkmate():
        facts.append(TacticFact(tag="checkmate"))
        return facts

    if classification in ("inaccuracy", "blunder", "mistake", "miss"):
        if ma is not None and ma < 0 and (mb is None or mb >= 0):
            facts.append(TacticFact(tag="allows_mate", value_diff=abs(ma)))
        elif mb is not None and mb > 0 and (ma is None or ma <= 0):
            facts.append(TacticFact(tag="missed_mate", value_diff=mb))

    if mb is not None and mb > 0 and ma is not None and ma > 0 and ma <= mb and classification in ("best", "great", "brilliant"):
        facts.append(TacticFact(tag="forcing_mate", value_diff=ma))

    # Castling
    if board_before.is_castling(move):
        facts.append(TacticFact(tag="castling"))

    # Promotion
    if move.promotion:
        facts.append(TacticFact(tag="promotion", piece=PIECE_LETTER[move.promotion]))

    # Sacrifice on brilliant move
    if classification == "brilliant":
        moved = board_before.piece_at(move.from_square)
        facts.append(
            TacticFact(
                tag="sacrifice",
                piece=PIECE_LETTER[moved.piece_type] if moved else None,
                square=chess.square_name(move.to_square),
            )
        )

    # Check if the played move created a fork or pin
    fork_created = detect_fork(board_after, move.to_square)
    if fork_created and classification in ("brilliant", "great", "best", "excellent", "good"):
        facts.append(fork_created)

    pin_created = detect_pin(board_after, mover_color)
    if pin_created and classification in ("brilliant", "great", "best") and not board_before.is_pinned(not mover_color, chess.parse_square(pin_created.square)):
        facts.append(pin_created)

    # Check if the played move hangs a piece
    if classification in ("inaccuracy", "mistake", "blunder"):
        if _is_hanging(board_after, move.to_square):
            p = board_after.piece_at(move.to_square)
            if p and p.piece_type >= chess.KNIGHT:
                facts.append(
                    TacticFact(
                        tag="hangs_moved_piece",
                        piece=PIECE_LETTER[p.piece_type],
                        square=chess.square_name(move.to_square),
                    )
                )
        else:
            # Check if another high-value piece became hanging
            for sq in chess.SQUARES:
                if sq == move.to_square:
                    continue
                p = board_after.piece_at(sq)
                if p and p.color == mover_color and p.piece_type >= chess.KNIGHT:
                    if _is_hanging(board_after, sq) and not _is_hanging(board_before, sq):
                        facts.append(
                            TacticFact(
                                tag="hangs_other_piece",
                                piece=PIECE_LETTER[p.piece_type],
                                square=chess.square_name(sq),
                            )
                        )
                        break

        # Check if opponent's punishment PV starts with a fork or big material gain
        if pv_after_uci:
            sim_opp = board_after.copy(stack=False)
            try:
                opp_mv = chess.Move.from_uci(pv_after_uci[0])
                if opp_mv in sim_opp.legal_moves:
                    sim_opp.push(opp_mv)
                    opp_fork = detect_fork(sim_opp, opp_mv.to_square)
                    if opp_fork:
                        facts.append(
                            TacticFact(
                                tag="allows_fork",
                                piece=opp_fork.piece,
                                square=opp_fork.square,
                                targets=opp_fork.targets,
                            )
                        )
            except Exception:
                pass

            # Material loss in PV
            sim_pv = board_after.copy(stack=False)
            diff_start = material_diff(board_after, mover_color)
            for uci in pv_after_uci[:4]:
                try:
                    mv = chess.Move.from_uci(uci)
                    if mv in sim_pv.legal_moves:
                        sim_pv.push(mv)
                    else:
                        break
                except Exception:
                    break
            mat_drop = diff_start - material_diff(sim_pv, mover_color)
            if mat_drop >= 2:
                facts.append(TacticFact(tag="loses_material", value_diff=mat_drop))

    # Check if the player missed a tactic (when PV best wins material or forks)
    if pv_best_uci and classification in ("inaccuracy", "mistake", "miss", "blunder"):
        try:
            best_mv = chess.Move.from_uci(pv_best_uci[0])
            if best_mv != move and best_mv in board_before.legal_moves:
                sim_best = board_before.copy(stack=False)
                sim_best.push(best_mv)
                best_fork = detect_fork(sim_best, best_mv.to_square)
                if best_fork:
                    facts.append(
                        TacticFact(
                            tag="missed_fork",
                            piece=best_fork.piece,
                            square=chess.square_name(best_mv.to_square),
                            targets=best_fork.targets,
                        )
                    )
                if board_before.is_capture(best_mv):
                    cap = board_before.piece_at(best_mv.to_square)
                    if cap and PIECE_VALUES[cap.piece_type] >= 3 and _is_hanging(board_before, best_mv.to_square):
                        facts.append(
                            TacticFact(
                                tag="missed_free_piece",
                                piece=PIECE_LETTER[cap.piece_type],
                                square=chess.square_name(best_mv.to_square),
                            )
                        )
        except Exception:
            pass

    if board_after.is_check() and not board_after.is_checkmate():
        facts.append(TacticFact(tag="gives_check"))

    # Deduplicate by tag preserving order
    seen: set[str] = set()
    unique: list[TacticFact] = []
    for f in facts:
        if f.tag not in seen:
            seen.add(f.tag)
            unique.append(f)
    return unique
