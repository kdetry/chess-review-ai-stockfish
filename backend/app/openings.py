from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

import chess

from .config import DATA_DIR

OPENINGS_JSON = DATA_DIR / "openings.json"

# Built-in fallback openings (matched by normalized UCI move sequence)
_BUILTIN_OPENINGS: list[tuple[str, str, str]] = [
    ("e2e4", "B00", "King's Pawn Game"),
    ("d2d4", "A40", "Queen's Pawn Game"),
    ("c2c4", "A10", "English Opening"),
    ("g1f3", "A04", "Réti Opening"),
    ("e2e4 e7e5", "C20", "King's Pawn Game"),
    ("e2e4 c7c5", "B20", "Sicilian Defense"),
    ("e2e4 e7e6", "C00", "French Defense"),
    ("e2e4 c7c6", "B10", "Caro-Kann Defense"),
    ("e2e4 d7d5", "B01", "Scandinavian Defense"),
    ("e2e4 d7d6", "B07", "Pirc Defense"),
    ("e2e4 g8f6", "B02", "Alekhine Defense"),
    ("e2e4 e7e5 g1f3 b8c6", "C44", "King's Knight Opening"),
    ("e2e4 e7e5 g1f3 b8c6 f1b5", "C60", "Ruy Lopez"),
    ("e2e4 e7e5 g1f3 b8c6 f1b5 a7a6", "C65", "Ruy Lopez: Morphy Defense"),
    ("e2e4 e7e5 g1f3 b8c6 f1c4", "C50", "Italian Game"),
    ("e2e4 e7e5 g1f3 b8c6 f1c4 f8c5", "C50", "Italian Game: Giuoco Piano"),
    ("e2e4 e7e5 g1f3 b8c6 f1c4 g8f6", "C55", "Two Knights Defense"),
    ("e2e4 e7e5 g1f3 b8c6 d2d4", "C44", "Scotch Game"),
    ("e2e4 e7e5 g1f3 b8c6 d2d4 e5d4 f3d4", "C45", "Scotch Game"),
    ("e2e4 e7e5 g1f3 g8f6", "C42", "Petrov's Defense"),
    ("e2e4 e7e5 g1f3 d7d6", "C41", "Philidor Defense"),
    ("e2e4 e7e5 f2f4", "C30", "King's Gambit"),
    ("e2e4 e7e5 b1c3", "C25", "Vienna Game"),
    ("e2e4 e7e5 f1c4", "C23", "Bishop's Opening"),
    ("e2e4 c7c5 g1f3", "B20", "Sicilian Defense: Open"),
    ("e2e4 c7c5 g1f3 d7d6", "B50", "Sicilian Defense: Classical"),
    ("e2e4 c7c5 g1f3 b8c6", "B30", "Sicilian Defense: Old Sicilian"),
    ("e2e4 c7c5 g1f3 e7e6", "B40", "Sicilian Defense: French Variation"),
    ("e2e4 c7c5 c2c3", "B22", "Sicilian Defense: Alapin Variation"),
    ("e2e4 c7c5 b1c3", "B23", "Sicilian Defense: Closed"),
    ("e2e4 e7e6 d2d4 d7d5", "C00", "French Defense"),
    ("e2e4 e7e6 d2d4 d7d5 e4e5", "C02", "French Defense: Advance Variation"),
    ("e2e4 e7e6 d2d4 d7d5 e4d5", "C01", "French Defense: Exchange Variation"),
    ("e2e4 e7e6 d2d4 d7d5 b1c3", "C10", "French Defense: Paulsen Variation"),
    ("e2e4 c7c6 d2d4 d7d5", "B10", "Caro-Kann Defense"),
    ("e2e4 c7c6 d2d4 d7d5 e4e5", "B12", "Caro-Kann Defense: Advance Variation"),
    ("e2e4 c7c6 d2d4 d7d5 e4d5", "B13", "Caro-Kann Defense: Exchange Variation"),
    ("d2d4 d7d5", "D00", "Queen's Pawn Game"),
    ("d2d4 d7d5 c2c4", "D06", "Queen's Gambit"),
    ("d2d4 d7d5 c2c4 e7e6", "D30", "Queen's Gambit Declined"),
    ("d2d4 d7d5 c2c4 c7c6", "D10", "Slav Defense"),
    ("d2d4 d7d5 c2c4 d5c4", "D20", "Queen's Gambit Accepted"),
    ("d2d4 d7d5 c1f4", "D00", "London System"),
    ("d2d4 g8f6 c2c4", "A45", "Indian Defense"),
    ("d2d4 g8f6 c2c4 g7g6", "E60", "King's Indian Defense"),
    ("d2d4 g8f6 c2c4 e7e6 g1f3 b7b6", "E12", "Queen's Indian Defense"),
    ("d2d4 g8f6 c2c4 e7e6 b1c3 f8b4", "E20", "Nimzo-Indian Defense"),
    ("d2d4 g8f6 c1f4", "A45", "London System"),
]


class OpeningBook:
    def __init__(self, json_path: Path = OPENINGS_JSON) -> None:
        self.by_fen: dict[str, tuple[str, str]] = {}
        self.by_uci: dict[str, tuple[str, str]] = {}
        self._load(json_path)

    def _load(self, json_path: Path) -> None:
        if json_path.exists():
            try:
                data = json.loads(json_path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    fen_map = data.get("by_fen", {})
                    uci_map = data.get("by_uci", {})
                    for k, v in fen_map.items():
                        self.by_fen[k] = (v[0], v[1])
                    for k, v in uci_map.items():
                        self.by_uci[k] = (v[0], v[1])
            except Exception:
                pass
        if not self.by_uci and not self.by_fen:
            for uci_seq, eco, name in _BUILTIN_OPENINGS:
                self.by_uci[uci_seq] = (eco, name)
                board = chess.Board()
                valid = True
                for mv in uci_seq.split():
                    try:
                        board.push_uci(mv)
                    except Exception:
                        valid = False
                        break
                if valid:
                    self.by_fen[self._fen_key(board.fen())] = (eco, name)

    @staticmethod
    def _fen_key(fen: str) -> str:
        # Piece placement, side to move, castling rights, en passant
        return " ".join(fen.split(" ")[:4])

    def lookup(self, fen: str, uci_history: list[str]) -> Optional[tuple[str, str]]:
        key = self._fen_key(fen)
        if key in self.by_fen:
            return self.by_fen[key]
        uci_key = " ".join(uci_history)
        if uci_key in self.by_uci:
            return self.by_uci[uci_key]
        return None
