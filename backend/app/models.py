from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

Classification = Literal[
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
]

Lang = Literal["tr", "en"]
Side = Literal["white", "black"]


class LocalizedText(BaseModel):
    tr: str
    en: str


class EngineLine(BaseModel):
    uci_moves: list[str] = Field(default_factory=list)
    san_moves: list[str] = Field(default_factory=list)
    eval_cp: Optional[int] = None  # From White's perspective
    mate: Optional[int] = None  # From White's perspective (+N white mates, -N black mates)
    win_pct_white: float = 50.0


class TacticFact(BaseModel):
    tag: str
    piece: Optional[str] = None
    target: Optional[str] = None
    square: Optional[str] = None
    value_diff: Optional[int] = None
    targets: list[str] = Field(default_factory=list)


class MoveAnalysis(BaseModel):
    ply: int  # 1-based half-move index
    move_number: int  # 1-based full move number
    side: Side
    san: str
    uci: str
    from_square: str
    to_square: str
    piece: str  # P, N, B, R, Q, K
    captured: Optional[str] = None
    is_check: bool = False
    is_checkmate: bool = False
    fen_before: str
    fen_after: str
    # Evaluations from White's perspective
    eval_before_cp: Optional[int] = None
    mate_before: Optional[int] = None
    eval_after_cp: Optional[int] = None
    mate_after: Optional[int] = None
    win_pct_before_white: float = 50.0
    win_pct_after_white: float = 50.0
    win_pct_loss: float = 0.0  # From moving side's perspective (0..100)
    accuracy: float = 100.0
    classification: Classification
    best_move_uci: Optional[str] = None
    best_move_san: Optional[str] = None
    best_move_from: Optional[str] = None
    best_move_to: Optional[str] = None
    second_best_move_san: Optional[str] = None
    pv_best_uci: list[str] = Field(default_factory=list)  # From fen_before (engine #1 line)
    pv_best_san: list[str] = Field(default_factory=list)
    pv_after_uci: list[str] = Field(default_factory=list)  # Punishment/continuation from fen_after
    pv_after_san: list[str] = Field(default_factory=list)
    opening_name: Optional[str] = None
    opening_eco: Optional[str] = None
    tactics: list[TacticFact] = Field(default_factory=list)
    explanation: LocalizedText
    coach_source: Literal["rule", "gemini"] = "rule"
    is_key_moment: bool = False
    clock: Optional[str] = None


class MissedMateItem(BaseModel):
    ply: int
    move_number: int
    side: Side
    played_san: str
    mate_in: int
    best_move_san: Optional[str] = None
    pv_best_san: list[str] = Field(default_factory=list)


class SideSummary(BaseModel):
    accuracy: float
    avg_cp_loss: float
    estimated_elo: int
    counts: dict[Classification, int]
    missed_mates: list[MissedMateItem] = Field(default_factory=list)


class GameMetadata(BaseModel):
    event: str = ""
    site: str = ""
    date: str = ""
    white: str = "White"
    black: str = "Black"
    white_elo: Optional[int] = None
    black_elo: Optional[int] = None
    result: str = "*"
    time_control: str = ""
    termination: str = ""
    url: Optional[str] = None
    opening_eco: Optional[str] = None
    opening_name: Optional[str] = None
    source: Literal["pgn", "chesscom"] = "pgn"


class GameReview(BaseModel):
    game_id: str
    metadata: GameMetadata
    depth: int
    engine_name: str
    initial_fen: str
    pgn: str
    summary_white: SideSummary
    summary_black: SideSummary
    coach_overview: Optional[LocalizedText] = None
    coach_overview_source: Literal["rule", "gemini"] = "rule"
    moves: list[MoveAnalysis]
    key_moment_plies: list[int] = Field(default_factory=list)
    gemini_used: bool = False
    gemini_model: Optional[str] = None
    analyzed_at: str


class AnalyzeRequest(BaseModel):
    pgn: str = Field(..., min_length=5)
    depth: Optional[int] = Field(default=None, ge=8, le=22)
    use_gemini: bool = True
    lang: Optional[Lang] = None
    source: Literal["pgn", "chesscom"] = "pgn"
    game_url: Optional[str] = None
    force_refresh: bool = False


class CoachExplainRequest(BaseModel):
    game_id: str
    ply: int
    lang: Optional[Lang] = None
    question: Optional[str] = None


class PlayerReportRequest(BaseModel):
    game_id: str
    side: Side
    lang: Optional[Lang] = None
    force_refresh: bool = False


class CoachExplainResponse(BaseModel):
    ply: int
    explanation: LocalizedText
    source: Literal["rule", "gemini"]
    model: Optional[str] = None
    error: Optional[str] = None


class ConfigResponse(BaseModel):
    default_lang: Lang
    supported_langs: list[Lang]
    stockfish_available: bool
    stockfish_path: Optional[str]
    default_depth: int
    gemini_enabled: bool
    gemini_model: str
    gemini_thinking_level: str


class ChessComGameSummary(BaseModel):
    url: str
    pgn: str
    end_time: int
    time_class: str
    time_control: str
    rules: str
    rated: bool
    white_username: str
    white_rating: int
    white_result: str
    black_username: str
    black_rating: int
    black_result: str
    user_color: Side
    user_outcome: Literal["win", "loss", "draw"]
    opening_name: Optional[str] = None
    eco_url: Optional[str] = None
    move_count: int = 0
