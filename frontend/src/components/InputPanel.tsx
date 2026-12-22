import React, { useEffect, useState, useRef } from 'react';
import {
  Search,
  Upload,
  Sparkles,
  Loader2,
  Play,
  AlertTriangle,
  FileText,
  Clock,
} from 'lucide-react';
import {
  AnalyzeProgress,
  ChessComGameSummary,
  ConfigResponse,
  Lang,
} from '../types';
import { t } from '../i18n';
import { fetchChessComGames } from '../api';

const SAMPLE_PGN = `[Event "Live Chess"]
[Site "Chess.com"]
[Date "2026.12.10"]
[White "DemoPlayer"]
[Black "ClubOpponent"]
[Result "1-0"]
[WhiteElo "1420"]
[BlackElo "1410"]
[TimeControl "600"]

1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 4. c3 Nf6 5. d4 exd4 6. cxd4 Bb4+ 7. Nc3 Nxe4 8. O-O Bxc3 9. d5 Bf6 10. Re1 Ne7 11. Rxe4 d6 12. Bg5 Bxg5 13. Nxg5 O-O 14. Nxh7 Kxh7 15. Qh5+ Kg8 16. Rh4 f5 17. Re1 Rf6 18. Qh8+ Kf7 19. Qxd8 1-0`;

interface InputPanelProps {
  lang: Lang;
  config: ConfigResponse | null;
  analyzing: boolean;
  progress: AnalyzeProgress | null;
  error: string | null;
  onAnalyze: (opts: {
    pgn: string;
    depth: number;
    useGemini: boolean;
    source: 'pgn' | 'chesscom';
    gameUrl?: string;
  }) => void;
}

export const InputPanel: React.FC<InputPanelProps> = ({
  lang,
  config,
  analyzing,
  progress,
  error,
  onAnalyze,
}) => {
  const [tab, setTab] = useState<'chesscom' | 'pgn'>('chesscom');
  const [username, setUsername] = useState('');
  const [games, setGames] = useState<ChessComGameSummary[]>([]);
  const [loadingGames, setLoadingGames] = useState(false);
  const [fetchError, setFetchError] = useState<string | null>(null);

  const [pgn, setPgn] = useState('');
  const [depth, setDepth] = useState<number>(config?.default_depth ?? 12);
  const [useGemini, setUseGemini] = useState<boolean>(config?.gemini_enabled ?? true);

  useEffect(() => {
    if (config) {
      setDepth(config.default_depth);
      setUseGemini(config.gemini_enabled);
    }
  }, [config]);

  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const handleFetchGames = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!username.trim()) return;
    setLoadingGames(true);
    setFetchError(null);
    try {
      const list = await fetchChessComGames(username.trim(), 20);
      setGames(list);
      if (!list.length) setFetchError(t(lang, 'noGames'));
    } catch (err) {
      setFetchError(err instanceof Error ? err.message : String(err));
      setGames([]);
    } finally {
      setLoadingGames(false);
    }
  };

  const handleFileUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === 'string') {
        setPgn(reader.result);
      }
    };
    reader.readAsText(file);
  };

  const stageLabel = (stage: string) => {
    if (stage === 'gemini') return t(lang, 'stageGemini');
    if (stage === 'classifying') return t(lang, 'stageClassify');
    if (stage === 'cached') return t(lang, 'stageCached');
    return t(lang, 'stageEngine');
  };

  return (
    <div className="max-w-4xl mx-auto px-4 py-8 space-y-6">
      {/* Hero */}
      <div className="text-center space-y-2">
        <h1 className="text-3xl sm:text-4xl font-extrabold tracking-tight text-white">
          {t(lang, 'appTitle')}
        </h1>
        <p className="text-sm text-[#a8a49b] max-w-xl mx-auto">
          {lang === 'tr'
            ? 'Stockfish derin motor analizi, Chess.com tarzı hamle sınıflandırması (!!, !, ★, ?!, ?, ✗, ??) ve Gemini Türkçe/İngilizce koç yorumlarıyla maçlarını incele.'
            : 'Review your games with deep Stockfish evaluation, Chess.com-style move classifications (!!, !, ★, ?!, ?, ✗, ??), and bilingual Gemini coach explanations.'}
        </p>
      </div>

      {/* System Warnings */}
      {config && !config.stockfish_available && (
        <div className="bg-[#422a27] border border-[#fa412d]/50 rounded-xl p-3 flex items-center gap-2.5 text-sm text-[#ffb3aa]">
          <AlertTriangle className="w-5 h-5 shrink-0" />
          <span>{t(lang, 'stockfishMissing')}</span>
        </div>
      )}

      {/* Analysis Settings Bar */}
      <div className="bg-[#2b2925] border border-[#3a3731] rounded-xl p-4 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-2">
          <span className="text-xs font-semibold text-[#b3afa6]">
            {t(lang, 'depthLabel')}:
          </span>
          {[
            { label: t(lang, 'depthFast'), val: 12 },
            { label: t(lang, 'depthBalanced'), val: 15 },
            { label: t(lang, 'depthDeep'), val: 18 },
          ].map((opt) => (
            <button
              key={opt.val}
              onClick={() => setDepth(opt.val)}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition ${
                depth === opt.val
                  ? 'bg-[#81b64c] text-[#141411]'
                  : 'bg-[#21201d] text-[#c7c3ba] hover:bg-[#36342f]'
              }`}
            >
              {opt.label} <span className="font-mono opacity-75">({opt.val})</span>
            </button>
          ))}
        </div>

        <label
          className={`flex items-center gap-2 text-xs font-medium select-none ${
            config?.gemini_enabled
              ? 'text-[#e8e6e1] cursor-pointer'
              : 'text-[#807c74] cursor-not-allowed'
          }`}
          title={!config?.gemini_enabled ? t(lang, 'geminiMissingKey') : undefined}
        >
          <input
            type="checkbox"
            checked={Boolean(config?.gemini_enabled && useGemini)}
            disabled={!config?.gemini_enabled}
            onChange={(e) => setUseGemini(e.target.checked)}
            className="accent-[#26c2a3] w-4 h-4 rounded"
          />
          <Sparkles
            className={`w-4 h-4 ${
              config?.gemini_enabled && useGemini ? 'text-[#26c2a3]' : 'text-[#6e6a63]'
            }`}
          />
          <span>{t(lang, 'geminiToggle')}</span>
          {!config?.gemini_enabled && (
            <span className="text-[10px] bg-[#21201d] px-2 py-0.5 rounded text-[#9c988f]">
              {t(lang, 'geminiOff')}
            </span>
          )}
        </label>
      </div>

      {/* Live Analyzing Overlay Card */}
      {analyzing && (
        <div className="bg-[#2b2925] border border-[#81b64c]/60 rounded-xl p-5 space-y-3 shadow-xl">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2.5 text-white font-bold text-sm">
              <Loader2 className="w-5 h-5 text-[#81b64c] animate-spin" />
              <span>{t(lang, 'analyzingTitle')}</span>
            </div>
            <span className="font-mono font-bold text-[#81b64c] text-sm">
              {progress?.percent ?? 0}%
            </span>
          </div>
          <div className="w-full h-2.5 bg-[#1b1a17] rounded-full overflow-hidden">
            <div
              className="h-full bg-gradient-to-r from-[#81b64c] to-[#26c2a3] transition-all duration-300"
              style={{ width: `${Math.max(4, progress?.percent ?? 4)}%` }}
            />
          </div>
          <div className="text-xs text-[#a9a59c] flex items-center justify-between">
            <span>{stageLabel(progress?.stage ?? 'evaluating')}</span>
            {progress && progress.total > 1 && (
              <span className="font-mono">
                {progress.current}/{progress.total}
              </span>
            )}
          </div>
        </div>
      )}

      {error && (
        <div className="bg-[#422a27] border border-[#fa412d]/50 rounded-xl p-3 text-xs text-[#ffb3aa]">
          <strong>{t(lang, 'errorPrefix')}:</strong> {error}
        </div>
      )}

      {/* Main Input Card */}
      <div className="bg-[#2b2925] border border-[#3a3731] rounded-2xl overflow-hidden shadow-2xl shadow-black/30">
        {/* Tabs */}
        <div className="grid grid-cols-2 border-b border-[#3a3731]">
          <button
            onClick={() => setTab('chesscom')}
            className={`py-3.5 text-sm font-bold transition flex items-center justify-center gap-2 ${
              tab === 'chesscom'
                ? 'bg-[#35332d] text-white border-b-2 border-[#81b64c]'
                : 'text-[#9e9a91] hover:text-white'
            }`}
          >
            <Search className="w-4 h-4" />
            {t(lang, 'tabChessCom')}
          </button>
          <button
            onClick={() => setTab('pgn')}
            className={`py-3.5 text-sm font-bold transition flex items-center justify-center gap-2 ${
              tab === 'pgn'
                ? 'bg-[#35332d] text-white border-b-2 border-[#81b64c]'
                : 'text-[#9e9a91] hover:text-white'
            }`}
          >
            <FileText className="w-4 h-4" />
            {t(lang, 'tabPgn')}
          </button>
        </div>

        <div className="p-5">
          {tab === 'chesscom' ? (
            <div className="space-y-4">
              <form onSubmit={handleFetchGames} className="flex gap-2">
                <input
                  type="text"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  placeholder={t(lang, 'usernamePlaceholder')}
                  className="flex-1 bg-[#1e1d1a] border border-[#3f3c36] focus:border-[#81b64c] rounded-xl px-4 py-2.5 text-sm text-white placeholder-[#78746c] outline-none"
                />
                <button
                  type="submit"
                  disabled={loadingGames || !username.trim()}
                  className="px-5 py-2.5 rounded-xl bg-[#81b64c] hover:bg-[#91c45c] disabled:opacity-50 text-[#141411] text-sm font-bold flex items-center gap-2 transition shrink-0"
                >
                  {loadingGames ? (
                    <Loader2 className="w-4 h-4 animate-spin" />
                  ) : (
                    <Search className="w-4 h-4" />
                  )}
                  {loadingGames ? t(lang, 'fetching') : t(lang, 'fetchGames')}
                </button>
              </form>

              {fetchError && (
                <div className="text-xs text-[#ff9d92] bg-[#422a27]/70 rounded-lg px-3 py-2">
                  {fetchError}
                </div>
              )}

              {games.length > 0 && (
                <div className="space-y-2 max-h-[420px] overflow-y-auto pr-1">
                  {games.map((g) => {
                    const outcomeStyle =
                      g.user_outcome === 'win'
                        ? 'bg-[#81b64c]/20 text-[#9ee05e] border-[#81b64c]/40'
                        : g.user_outcome === 'loss'
                        ? 'bg-[#fa412d]/15 text-[#ff8b7d] border-[#fa412d]/40'
                        : 'bg-[#6e6a63]/20 text-[#d0ccc3] border-[#6e6a63]/40';
                    const dateStr = g.end_time
                      ? new Date(g.end_time * 1000).toLocaleDateString(
                          lang === 'tr' ? 'tr-TR' : 'en-US'
                        )
                      : '';
                    return (
                      <div
                        key={g.url}
                        className="flex items-center justify-between gap-3 p-3 rounded-xl bg-[#21201d] hover:bg-[#2a2824] border border-[#35332e] transition"
                      >
                        <div className="min-w-0 space-y-1">
                          <div className="flex items-center gap-2 flex-wrap">
                            <span
                              className={`text-[10px] font-bold uppercase px-2 py-0.5 rounded border ${outcomeStyle}`}
                            >
                              {t(lang, g.user_outcome)}
                            </span>
                            <span className="text-xs font-semibold text-white truncate">
                              {g.white_username}{' '}
                              <span className="text-[#8e8a81] font-mono">
                                ({g.white_rating})
                              </span>{' '}
                              vs {g.black_username}{' '}
                              <span className="text-[#8e8a81] font-mono">
                                ({g.black_rating})
                              </span>
                            </span>
                          </div>
                          <div className="text-[11px] text-[#9a968d] flex items-center gap-2.5 flex-wrap">
                            <span className="flex items-center gap-1 capitalize">
                              <Clock className="w-3 h-3" />
                              {g.time_class}
                            </span>
                            <span>
                              {g.move_count} {t(lang, 'movesCount')}
                            </span>
                            <span>{dateStr}</span>
                            {g.opening_name && (
                              <span className="text-[#c9a676] truncate max-w-[260px]">
                                {g.opening_name}
                              </span>
                            )}
                          </div>
                        </div>

                        <button
                          disabled={analyzing || !config?.stockfish_available}
                          onClick={() =>
                            onAnalyze({
                              pgn: g.pgn,
                              depth,
                              useGemini: Boolean(config?.gemini_enabled && useGemini),
                              source: 'chesscom',
                              gameUrl: g.url,
                            })
                          }
                          className="shrink-0 px-3.5 py-2 rounded-lg bg-[#81b64c] hover:bg-[#91c45c] disabled:opacity-45 text-[#141411] text-xs font-bold flex items-center gap-1.5 transition"
                        >
                          <Play className="w-3.5 h-3.5 fill-current" />
                          {t(lang, 'analyzeBtn')}
                        </button>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          ) : (
            <div className="space-y-3">
              <textarea
                value={pgn}
                onChange={(e) => setPgn(e.target.value)}
                rows={9}
                placeholder={t(lang, 'pgnPlaceholder')}
                className="w-full bg-[#1e1d1a] border border-[#3f3c36] focus:border-[#81b64c] rounded-xl p-3.5 text-xs font-mono text-[#e8e6e1] placeholder-[#78746c] outline-none resize-y"
              />
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <input
                    ref={fileInputRef}
                    type="file"
                    accept=".pgn,.txt"
                    onChange={handleFileUpload}
                    className="hidden"
                  />
                  <button
                    type="button"
                    onClick={() => fileInputRef.current?.click()}
                    className="px-3 py-2 rounded-lg bg-[#35332d] hover:bg-[#413e37] text-xs font-medium text-[#e8e6e1] flex items-center gap-1.5 transition"
                  >
                    <Upload className="w-3.5 h-3.5" />
                    {t(lang, 'uploadPgn')}
                  </button>
                  <button
                    type="button"
                    onClick={() => setPgn(SAMPLE_PGN)}
                    className="px-3 py-2 rounded-lg bg-[#21201d] hover:bg-[#35332d] border border-[#3c3933] text-xs font-medium text-[#c9a676] transition"
                  >
                    {t(lang, 'loadSample')}
                  </button>
                </div>

                <button
                  disabled={analyzing || !pgn.trim() || !config?.stockfish_available}
                  onClick={() =>
                    onAnalyze({
                      pgn,
                      depth,
                      useGemini: Boolean(config?.gemini_enabled && useGemini),
                      source: 'pgn',
                    })
                  }
                  className="px-5 py-2.5 rounded-xl bg-[#81b64c] hover:bg-[#91c45c] disabled:opacity-45 text-[#141411] text-sm font-bold flex items-center gap-2 transition"
                >
                  <Play className="w-4 h-4 fill-current" />
                  {t(lang, 'analyzeBtn')}
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
