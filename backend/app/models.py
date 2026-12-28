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


class BatchGameInput(BaseModel):
    pgn: str = Field(..., min_length=5)
    url: Optional[str] = None
    time_class: str = "standard"
    end_time: int = 0
    user_color: Side = "white"
    user_outcome: Literal["win", "loss", "draw"] = "draw"
    opponent: str = ""
    opponent_rating: Optional[int] = None
    user_rating: Optional[int] = None


class BatchAnalyzeRequest(BaseModel):
    username: str = Field(..., min_length=1)
    games: list[BatchGameInput] = Field(..., min_length=1, max_length=30)
    depth: int = Field(default=10, ge=8, le=18)
    use_gemini: bool = True
    lang: Optional[Lang] = None
    filter_time_class: str = "all"


class BatchGamePoint(BaseModel):
    index: int  # 1-based chronological order (oldest -> newest)
    game_id: str
    date: str
    end_time: int
    opponent: str
    color: Side
    outcome: Literal["win", "loss", "draw"]
    time_class: str
    user_rating: Optional[int] = None
    opponent_rating: Optional[int] = None
    accuracy: float
    estimated_elo: int
    avg_cp_loss: float
    opening_eco: Optional[str] = None
    opening_name: Optional[str] = None
    move_count: int = 0
    final_material_diff: Optional[int] = None  # From user's perspective (+ ahead, - behind)
    final_eval_cp: Optional[int] = None  # From user's perspective
    final_mate: Optional[int] = None  # From user's perspective
    brilliants: int = 0
    greats: int = 0
    inaccuracies: int = 0
    mistakes: int = 0
    misses: int = 0
    blunders: int = 0
    missed_mates: int = 0


class OpeningAggregateStat(BaseModel):
    name: str
    eco: Optional[str] = None
    side: Optional[Side] = None
    games: int
    wins: int
    draws: int
    losses: int
    win_rate: float
    avg_accuracy: float
    avg_blunders: float


class BucketStat(BaseModel):
    key: str
    games: int
    wins: int
    draws: int
    losses: int
    win_rate: float
    avg_accuracy: float
    avg_blunders: float


class PhaseAggregateStat(BaseModel):
    phase: Literal["opening", "middlegame", "endgame"]
    total_moves: int
    avg_accuracy: float
    mistakes: int
    blunders: int
    brilliants: int
    low_sample: bool = False


class TimeManagementStat(BaseModel):
    games_with_clock: int = 0
    total_blunders_with_clock: int = 0
    blunders_in_time_trouble: int = 0
    blunder_time_trouble_pct: float = 0.0
    impulsive_blunders: int = 0
    impulsive_mistakes: int = 0
    avg_move_time_sec: Optional[float] = None
    low_time_threshold_sec: float = 120.0
    impulsive_threshold_sec: float = 5.0


class ConversionStat(BaseModel):
    winning_positions_reached: int = 0
    converted_wins: int = 0
    conversion_rate: Optional[float] = None
    losing_positions_faced: int = 0
    saved_games: int = 0
    resilience_rate: Optional[float] = None
    avg_first_blunder_move: Optional[float] = None
    first_blunder_games: int = 0
    termination_breakdown: dict[str, int] = Field(default_factory=dict)


class TacticProfileItem(BaseModel):
    tag: str
    count: int


class BatchKeyMoment(BaseModel):
    game_id: str
    ply: int
    move_number: int
    side: Side
    opponent: str
    date: str
    san: str
    classification: Classification
    fen_before: str
    from_square: str
    to_square: str
    best_move_uci: Optional[str] = None
    best_move_san: Optional[str] = None
    best_move_from: Optional[str] = None
    best_move_to: Optional[str] = None
    pv_best_san: list[str] = Field(default_factory=list)
    pv_after_san: list[str] = Field(default_factory=list)
    pv_after_uci: list[str] = Field(default_factory=list)
    eval_before_cp: Optional[int] = None
    mate_before: Optional[int] = None
    eval_after_cp: Optional[int] = None
    mate_after: Optional[int] = None
    win_pct_loss: float = 0.0
    missed_mate_in: Optional[int] = None
    clock: Optional[str] = None
    move_time_sec: Optional[float] = None
    phase: Optional[str] = None
    explanation: LocalizedText
    coach_title: Optional[LocalizedText] = None
    coach_lesson: Optional[LocalizedText] = None


class BatchCoachSummary(BaseModel):
    headline: LocalizedText
    executive_summary: LocalizedText
    strengths: dict[Lang, list[str]]
    habits_to_fix: dict[Lang, list[str]]
    study_plan: dict[Lang, list[str]]  # 4-week plan


class BatchReport(BaseModel):
    batch_id: str
    username: str
    game_count: int
    depth: int
    filter_time_class: str
    cached_hits: int = 0
    wins: int
    draws: int
    losses: int
    win_rate: float
    avg_accuracy: float
    median_accuracy: float = 0.0
    accuracy_delta: float  # second half avg - first half avg
    avg_estimated_elo: int
    avg_cp_loss: float
    total_brilliants: int
    total_greats: int
    total_inaccuracies: int
    total_mistakes: int
    total_misses: int
    total_blunders: int
    total_missed_mates: int
    missed_mate_breakdown: dict[str, int] = Field(default_factory=dict)
    game_points: list[BatchGamePoint] = Field(default_factory=list)
    by_color: list[BucketStat] = Field(default_factory=list)
    by_time_class: list[BucketStat] = Field(default_factory=list)
    by_phase: list[PhaseAggregateStat] = Field(default_factory=list)
    openings_best: list[OpeningAggregateStat] = Field(default_factory=list)
    openings_worst: list[OpeningAggregateStat] = Field(default_factory=list)
    all_openings: list[OpeningAggregateStat] = Field(default_factory=list)
    tactic_profile: list[TacticProfileItem] = Field(default_factory=list)
    time_management: TimeManagementStat = Field(default_factory=TimeManagementStat)
    conversion: ConversionStat = Field(default_factory=ConversionStat)
    key_moments: list[BatchKeyMoment] = Field(default_factory=list)
    coach: BatchCoachSummary
    coach_source: str = "rule"
    gemini_used: bool = False
    gemini_model: Optional[str] = None
    created_at: str


class BatchPdfRequest(BaseModel):
    batch_id: str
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
