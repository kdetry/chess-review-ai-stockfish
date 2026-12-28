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

export interface BatchProgress {
  stage: string;
  game_index: number;
  total_games: number;
  game_percent: number;
  overall_percent: number;
  cached_hits: number;
  label: string;
  cache_hit?: boolean;
}

export interface BatchGamePoint {
  index: number;
  game_id: string;
  date: string;
  end_time: number;
  opponent: string;
  color: Side;
  outcome: 'win' | 'loss' | 'draw';
  time_class: string;
  user_rating?: number | null;
  opponent_rating?: number | null;
  accuracy: number;
  estimated_elo: number;
  avg_cp_loss: number;
  opening_eco?: string | null;
  opening_name?: string | null;
  move_count?: number;
  final_material_diff?: number | null;
  final_eval_cp?: number | null;
  final_mate?: number | null;
  brilliants: number;
  greats: number;
  inaccuracies: number;
  mistakes: number;
  misses: number;
  blunders: number;
  missed_mates: number;
}

export interface OpeningAggregateStat {
  name: string;
  eco?: string | null;
  side?: Side | null;
  games: number;
  wins: number;
  draws: number;
  losses: number;
  win_rate: number;
  avg_accuracy: number;
  avg_blunders: number;
}

export interface BucketStat {
  key: string;
  games: number;
  wins: number;
  draws: number;
  losses: number;
  win_rate: number;
  avg_accuracy: number;
  avg_blunders: number;
}

export interface PhaseAggregateStat {
  phase: 'opening' | 'middlegame' | 'endgame';
  total_moves: number;
  avg_accuracy: number;
  mistakes: number;
  blunders: number;
  brilliants: number;
  low_sample?: boolean;
}

export interface TimeManagementStat {
  games_with_clock: number;
  total_blunders_with_clock: number;
  blunders_in_time_trouble: number;
  blunder_time_trouble_pct: number;
  impulsive_blunders: number;
  impulsive_mistakes: number;
  avg_move_time_sec?: number | null;
  low_time_threshold_sec: number;
  impulsive_threshold_sec: number;
}

export interface ConversionStat {
  winning_positions_reached: number;
  converted_wins: number;
  conversion_rate?: number | null;
  losing_positions_faced: number;
  saved_games: number;
  resilience_rate?: number | null;
  avg_first_blunder_move?: number | null;
  first_blunder_games: number;
  termination_breakdown: Record<string, number>;
}

export interface TacticProfileItem {
  tag: string;
  count: number;
}

export interface BatchKeyMoment {
  game_id: string;
  ply: number;
  move_number: number;
  side: Side;
  opponent: string;
  date: string;
  san: string;
  classification: Classification;
  fen_before: string;
  from_square: string;
  to_square: string;
  best_move_uci?: string | null;
  best_move_san?: string | null;
  best_move_from?: string | null;
  best_move_to?: string | null;
  pv_best_san: string[];
  pv_after_san: string[];
  pv_after_uci?: string[];
  eval_before_cp?: number | null;
  mate_before?: number | null;
  eval_after_cp?: number | null;
  mate_after?: number | null;
  win_pct_loss: number;
  missed_mate_in?: number | null;
  clock?: string | null;
  move_time_sec?: number | null;
  phase?: string | null;
  explanation: LocalizedText;
  coach_title?: LocalizedText | null;
  coach_lesson?: LocalizedText | null;
}

export interface BatchCoachSummary {
  headline: LocalizedText;
  executive_summary: LocalizedText;
  strengths: Record<Lang, string[]>;
  habits_to_fix: Record<Lang, string[]>;
  study_plan: Record<Lang, string[]>;
}

export interface BatchReport {
  batch_id: string;
  username: string;
  game_count: number;
  depth: number;
  filter_time_class: string;
  cached_hits: number;
  wins: number;
  draws: number;
  losses: number;
  win_rate: number;
  avg_accuracy: number;
  median_accuracy?: number;
  accuracy_delta: number;
  avg_estimated_elo: number;
  avg_cp_loss: number;
  total_brilliants: number;
  total_greats: number;
  total_inaccuracies: number;
  total_mistakes: number;
  total_misses: number;
  total_blunders: number;
  total_missed_mates: number;
  missed_mate_breakdown: Record<string, number>;
  game_points: BatchGamePoint[];
  by_color: BucketStat[];
  by_time_class: BucketStat[];
  by_phase: PhaseAggregateStat[];
  openings_best: OpeningAggregateStat[];
  openings_worst: OpeningAggregateStat[];
  all_openings: OpeningAggregateStat[];
  tactic_profile: TacticProfileItem[];
  time_management?: TimeManagementStat;
  conversion?: ConversionStat;
  key_moments: BatchKeyMoment[];
  coach: BatchCoachSummary;
  coach_source: string;
  gemini_used: boolean;
  gemini_model?: string | null;
  created_at: string;
}

export interface BatchHistoryItem {
  batch_id: string;
  username: string;
  game_count: number;
  filter_time_class: string;
  avg_accuracy: number;
  win_rate: number;
  created_at: string;
}
