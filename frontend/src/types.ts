export type Lang = 'tr' | 'en';
export type Side = 'white' | 'black';

export type Classification =
  | 'book'
  | 'brilliant'
  | 'great'
  | 'best'
  | 'excellent'
  | 'good'
  | 'inaccuracy'
  | 'mistake'
  | 'miss'
  | 'blunder';

export interface LocalizedText {
  tr: string;
  en: string;
}

export interface TacticFact {
  tag: string;
  piece?: string | null;
  target?: string | null;
  square?: string | null;
  value_diff?: number | null;
  targets: string[];
}

export interface MoveAnalysis {
  ply: number;
  move_number: number;
  side: Side;
  san: string;
  uci: string;
  from_square: string;
  to_square: string;
  piece: string;
  captured?: string | null;
  is_check: boolean;
  is_checkmate: boolean;
  fen_before: string;
  fen_after: string;
  eval_before_cp?: number | null;
  mate_before?: number | null;
  eval_after_cp?: number | null;
  mate_after?: number | null;
  win_pct_before_white: number;
  win_pct_after_white: number;
  win_pct_loss: number;
  accuracy: number;
  classification: Classification;
  best_move_uci?: string | null;
  best_move_san?: string | null;
  best_move_from?: string | null;
  best_move_to?: string | null;
  second_best_move_san?: string | null;
  pv_best_uci: string[];
  pv_best_san: string[];
  pv_after_uci: string[];
  pv_after_san: string[];
  opening_name?: string | null;
  opening_eco?: string | null;
  tactics: TacticFact[];
  explanation: LocalizedText;
  coach_source: 'rule' | 'gemini';
  is_key_moment: boolean;
  clock?: string | null;
}

export interface MissedMateItem {
  ply: number;
  move_number: number;
  side: Side;
  played_san: string;
  mate_in: number;
  best_move_san?: string | null;
  pv_best_san: string[];
}

export interface SideSummary {
  accuracy: number;
  avg_cp_loss: number;
  estimated_elo: number;
  counts: Record<Classification, number>;
  missed_mates?: MissedMateItem[];
}

export interface GameMetadata {
  event: string;
  site: string;
  date: string;
  white: string;
  black: string;
  white_elo?: number | null;
  black_elo?: number | null;
  result: string;
  time_control: string;
  termination: string;
  url?: string | null;
  opening_eco?: string | null;
  opening_name?: string | null;
  source: 'pgn' | 'chesscom';
}

export interface GameReview {
  game_id: string;
  metadata: GameMetadata;
  depth: number;
  engine_name: string;
  initial_fen: string;
  pgn: string;
  summary_white: SideSummary;
  summary_black: SideSummary;
  coach_overview?: LocalizedText | null;
  coach_overview_source: 'rule' | 'gemini';
  moves: MoveAnalysis[];
  key_moment_plies: number[];
  gemini_used: boolean;
  gemini_model?: string | null;
  analyzed_at: string;
}

export interface ConfigResponse {
  default_lang: Lang;
  supported_langs: Lang[];
  stockfish_available: boolean;
  stockfish_path?: string | null;
  default_depth: number;
  gemini_enabled: boolean;
  gemini_model: string;
  gemini_thinking_level: string;
}

export interface ChessComGameSummary {
  url: string;
  pgn: string;
  end_time: number;
  time_class: string;
  time_control: string;
  rules: string;
  rated: boolean;
  white_username: string;
  white_rating: number;
  white_result: string;
  black_username: string;
  black_rating: number;
  black_result: string;
  user_color: Side;
  user_outcome: 'win' | 'loss' | 'draw';
  opening_name?: string | null;
  eco_url?: string | null;
  move_count: number;
}

export interface HistoryItem {
  game_id: string;
  white: string;
  black: string;
  result: string;
  date: string;
  depth: number;
  opening_name?: string | null;
  accuracy_white: number;
  accuracy_black: number;
  created_at: string;
}

export interface AnalyzeProgress {
  stage: string;
  current: number;
  total: number;
  percent: number;
}

export interface CoachExplainResponse {
  ply: number;
  explanation: LocalizedText;
  source: 'rule' | 'gemini';
  model?: string | null;
  error?: string | null;
}
