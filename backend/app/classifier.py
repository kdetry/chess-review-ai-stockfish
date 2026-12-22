from __future__ import annotations

import math
from typing import Optional

from .models import Classification, SideSummary

ALL_CLASSIFICATIONS: tuple[Classification, ...] = (
    "book",
    "brilliant",
    "great",
    "best",
    "excellent",
    "good",
    "inaccuracy",
    "mistake",
    "miss",
    "blunder",
)


def cp_to_win_pct(cp: Optional[int], mate: Optional[int]) -> float:
    """Convert White-perspective centipawn or mate score to White's Win% (0..100)."""
    if mate is not None:
        if mate > 0:
            # Faster mate is slightly higher
            return max(97.0, 100.0 - min(mate, 20) * 0.12)
        if mate < 0:
            return min(3.0, min(abs(mate), 20) * 0.12)
        return 50.0
    if cp is None:
        return 50.0
    clamped = max(-1000, min(1000, cp))
    return 50.0 + 50.0 * (2.0 / (1.0 + math.exp(-0.00368208 * clamped)) - 1.0)


def move_accuracy_from_loss(win_pct_loss: float) -> float:
    """Lichess-inspired per-move accuracy curve from ΔWin% (0..100)."""
    if win_pct_loss <= 0.0:
        return 100.0
    raw = 103.1668 * math.exp(-0.04354 * win_pct_loss) - 3.1669
    return max(0.0, min(100.0, raw))


def classify_move(
    *,
    is_book: bool,
    is_best_move: bool,
    is_checkmate: bool,
    is_sacrifice: bool,
    win_pct_best_mover: float,
    win_pct_after_mover: float,
    second_best_win_pct_mover: Optional[float],
    prev_move_was_mistake: bool,
    mate_before_mover: Optional[int],
    mate_after_mover: Optional[int],
) -> tuple[Classification, float]:
    """Return (classification, win_pct_loss) from the moving side's perspective."""
    win_loss = max(0.0, win_pct_best_mover - win_pct_after_mover)

    if is_book:
        return "book", round(win_loss, 2)

    if is_checkmate:
        return "best", 0.0

    # Brilliant move: top/near-top move, real active sacrifice, not already trivially winning
    # and does not leave mover worse.
    if (
        is_sacrifice
        and win_loss <= 1.5
        and 45.0 <= win_pct_after_mover <= 92.0
        and win_pct_best_mover < 94.0
    ):
        gap = (
            win_pct_best_mover - second_best_win_pct_mover
            if second_best_win_pct_mover is not None
            else 0.0
        )
        if gap >= 3.0:
            return "brilliant", round(win_loss, 2)

    # Great move: unique saving or winning move with big gap over #2
    if (
        is_best_move
        and second_best_win_pct_mover is not None
        and (win_pct_best_mover - second_best_win_pct_mover) >= 12.0
        and 30.0 <= win_pct_best_mover <= 96.0
    ):
        return "great", round(win_loss, 2)

    # Forced/found mate check
    if mate_before_mover is not None and mate_before_mover > 0:
        if mate_after_mover is None or mate_after_mover <= 0:
            if win_loss > 15.0:
                return ("miss" if prev_move_was_mistake else "blunder"), round(win_loss, 2)

    if mate_after_mover is not None and mate_after_mover < 0:
        if mate_before_mover is None or mate_before_mover >= 0:
            return "blunder", round(win_loss, 2)

    if is_best_move or win_loss <= 0.3:
        return "best", round(win_loss, 2)

    if win_loss <= 2.0:
        return "excellent", round(win_loss, 2)

    if win_loss <= 5.0:
        return "good", round(win_loss, 2)

    if win_loss <= 10.0:
        return "inaccuracy", round(win_loss, 2)

    if win_loss <= 20.0:
        if prev_move_was_mistake and win_pct_best_mover >= 60.0:
            return "miss", round(win_loss, 2)
        return "mistake", round(win_loss, 2)

    # Severe drop (>20% win chance lost)
    if prev_move_was_mistake and win_pct_best_mover >= 65.0 and win_pct_after_mover >= 40.0:
        return "miss", round(win_loss, 2)
    return "blunder", round(win_loss, 2)


def summarize_side(
    moves_accuracy: list[float],
    cp_losses: list[float],
    classifications: list[Classification],
    opponent_elo: Optional[int] = None,
) -> SideSummary:
    counts: dict[Classification, int] = {k: 0 for k in ALL_CLASSIFICATIONS}
    for c in classifications:
        counts[c] = counts.get(c, 0) + 1

    if moves_accuracy:
        avg_acc = sum(moves_accuracy) / len(moves_accuracy)
        # Slightly penalize big blunders like Chess.com CAPS feel
        harm = sum(1.0 / max(a, 15.0) for a in moves_accuracy)
        harm_acc = len(moves_accuracy) / harm
        accuracy = round(max(0.0, min(100.0, avg_acc * 0.65 + harm_acc * 0.35)), 1)
    else:
        accuracy = 0.0

    avg_cp_loss = round(sum(cp_losses) / len(cp_losses), 1) if cp_losses else 0.0

    # Rough playful Elo performance band based on accuracy (and anchored gently if known)
    base_est = int(round(350 + (accuracy / 100.0) ** 2.15 * 2450, -1))
    if opponent_elo and 400 <= opponent_elo <= 3200:
        est = int(round(base_est * 0.65 + opponent_elo * 0.35, -1))
    else:
        est = base_est
    est = max(400, min(2900, est))

    return SideSummary(
        accuracy=accuracy,
        avg_cp_loss=avg_cp_loss,
        estimated_elo=est,
        counts=counts,
    )
