import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Chess } from 'chess.js';
import { X } from 'lucide-react';
import {
  AnalyzeProgress,
  BatchHistoryItem,
  BatchProgress,
  BatchReport,
  ChessComGameSummary,
  ConfigResponse,
  GameReview,
  HistoryItem,
  Lang,
  Side,
} from './types';
import {
  analyzeBatchStream,
  analyzeGameStream,
  askCoachExplain,
  downloadBatchReportPdf,
  downloadPlayerReportPdf,
  fetchBatchById,
  fetchBatchHistory,
  fetchConfig,
  fetchHistory,
  fetchReviewById,
} from './api';
import { t } from './i18n';
import { playMoveSound } from './utils/sound';
import { TopBar } from './components/TopBar';
import { InputPanel } from './components/InputPanel';
import { EvalBar } from './components/EvalBar';
import { EvalGraph } from './components/EvalGraph';
import { ChessBoardView } from './components/ChessBoardView';
import { SummaryPanel } from './components/SummaryPanel';
import { CoachCard } from './components/CoachCard';
import { MoveList } from './components/MoveList';
import { ReviewControls } from './components/ReviewControls';
import { BatchReportView } from './components/BatchReportView';

interface PreviewState {
  mode: 'best' | 'reply';
  fens: string[];
  ucis: string[];
  sans: string[];
  step: number;
}

function buildLinePreview(startFen: string, ucis: string[], sans: string[], mode: 'best' | 'reply'): PreviewState | null {
  const chess = new Chess(startFen);
  const fens: string[] = [chess.fen()];
  const validUcis: string[] = [];
  const validSans: string[] = [];
  for (let i = 0; i < Math.min(ucis.length, 6); i++) {
    const uci = ucis[i];
    if (!uci || uci.length < 4) break;
    try {
      const mv = chess.move({
        from: uci.slice(0, 2),
        to: uci.slice(2, 4),
        promotion: uci.length > 4 ? uci[4] : undefined,
      });
      if (!mv) break;
      fens.push(chess.fen());
      validUcis.push(uci);
      validSans.push(sans[i] || mv.san);
    } catch {
      break;
    }
  }
  if (!validUcis.length) return null;
  return { mode, fens, ucis: validUcis, sans: validSans, step: 1 };
}

export default function App() {
  const [config, setConfig] = useState<ConfigResponse | null>(null);
  const [lang, setLang] = useState<Lang>('tr');

  const [review, setReview] = useState<GameReview | null>(null);
  const [currentPly, setCurrentPly] = useState<number>(0);
  const [orientation, setOrientation] = useState<Side>('white');
  const [rightTab, setRightTab] = useState<'summary' | 'moves'>('summary');

  const [analyzing, setAnalyzing] = useState(false);
  const [progress, setProgress] = useState<AnalyzeProgress | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [batchReport, setBatchReport] = useState<BatchReport | null>(null);
  const [batchAnalyzing, setBatchAnalyzing] = useState(false);
  const [batchProgress, setBatchProgress] = useState<BatchProgress | null>(null);
  const [batchPdfLoading, setBatchPdfLoading] = useState(false);
  const [batchPdfError, setBatchPdfError] = useState<string | null>(null);
  const batchAbortRef = useRef<AbortController | null>(null);

  const [isPlaying, setIsPlaying] = useState(false);
  const [autoPauseKey, setAutoPauseKey] = useState(true);
  const [soundEnabled, setSoundEnabled] = useState(true);
  const [speedMs, setSpeedMs] = useState(1150);

  const [preview, setPreview] = useState<PreviewState | null>(null);
  const [askingGemini, setAskingGemini] = useState(false);
  const [coachError, setCoachError] = useState<string | null>(null);
  const [reportLoadingSide, setReportLoadingSide] = useState<Side | null>(null);
  const [reportError, setReportError] = useState<string | null>(null);

  const [historyOpen, setHistoryOpen] = useState(false);
  const [historyTab, setHistoryTab] = useState<'single' | 'batch'>('single');
  const [historyItems, setHistoryItems] = useState<HistoryItem[]>([]);
  const [batchHistoryItems, setBatchHistoryItems] = useState<BatchHistoryItem[]>([]);

  const playTimerRef = useRef<number | null>(null);
  const previewTimerRef = useRef<number | null>(null);

  // Load backend config (default_lang comes from backend!)
  useEffect(() => {
    fetchConfig()
      .then((cfg) => {
        setConfig(cfg);
        setLang(cfg.default_lang);
      })
      .catch(() => {
        setConfig({
          default_lang: 'tr',
          supported_langs: ['tr', 'en'],
          stockfish_available: false,
          default_depth: 12,
          gemini_enabled: false,
          gemini_model: 'gemini-4-helium',
          gemini_thinking_level: 'low',
        });
      });
  }, []);

  const currentMove = useMemo(() => {
    if (!review || currentPly <= 0) return null;
    return review.moves[currentPly - 1] ?? null;
  }, [review, currentPly]);

  const currentFen = useMemo(() => {
    if (preview) {
      return preview.fens[preview.step] ?? preview.fens[0];
    }
    if (!review) return 'start';
    if (currentPly <= 0) return review.initial_fen;
    return review.moves[currentPly - 1]?.fen_after ?? review.initial_fen;
  }, [review, currentPly, preview]);

  const currentEval = useMemo(() => {
    if (!review) return { winWhite: 50, cp: 0, mate: null as number | null };
    if (currentPly <= 0) {
      const first = review.moves[0];
      return {
        winWhite: first?.win_pct_before_white ?? 50,
        cp: first?.eval_before_cp ?? 0,
        mate: first?.mate_before ?? null,
      };
    }
    const mv = review.moves[currentPly - 1];
    return {
      winWhite: mv.win_pct_after_white,
      cp: mv.eval_after_cp ?? null,
      mate: mv.mate_after ?? null,
    };
  }, [review, currentPly]);

  const jumpToPly = useCallback(
    (ply: number, withSound = true) => {
      if (!review) return;
      setPreview(null);
      setCoachError(null);
      const clamped = Math.max(0, Math.min(review.moves.length, ply));
      setCurrentPly(clamped);
      if (withSound && soundEnabled && clamped > 0) {
        const mv = review.moves[clamped - 1];
        if (mv) {
          playMoveSound({
            captured: Boolean(mv.captured),
            isCheck: mv.is_check,
            classification: mv.classification,
          });
        }
      }
    },
    [review, soundEnabled]
  );

  // Auto-playback timer with "Pause on Key Moments"
  useEffect(() => {
    if (playTimerRef.current) {
      window.clearTimeout(playTimerRef.current);
      playTimerRef.current = null;
    }
    if (!isPlaying || !review || preview) return;
    if (currentPly >= review.moves.length) {
      setIsPlaying(false);
      return;
    }
    playTimerRef.current = window.setTimeout(() => {
      const nextPly = currentPly + 1;
      const nextMove = review.moves[nextPly - 1];
      jumpToPly(nextPly, true);
      if (autoPauseKey && nextMove?.is_key_moment) {
        setIsPlaying(false);
      }
    }, speedMs);

    return () => {
      if (playTimerRef.current) window.clearTimeout(playTimerRef.current);
    };
  }, [isPlaying, currentPly, review, speedMs, autoPauseKey, preview, jumpToPly]);

  // Animated PV Line Preview timer
  useEffect(() => {
    if (previewTimerRef.current) {
      window.clearTimeout(previewTimerRef.current);
      previewTimerRef.current = null;
    }
    if (!preview) return;
    if (preview.step < preview.ucis.length) {
      previewTimerRef.current = window.setTimeout(() => {
        setPreview((p) => (p ? { ...p, step: p.step + 1 } : null));
        if (soundEnabled) playMoveSound({});
      }, 950);
    }
    return () => {
      if (previewTimerRef.current) window.clearTimeout(previewTimerRef.current);
    };
  }, [preview, soundEnabled]);

  // Keyboard shortcuts
  useEffect(() => {
    if (!review) return;
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement)?.tagName;
      if (tag === 'INPUT' || tag === 'TEXTAREA') return;
      if (e.key === 'ArrowRight') {
        e.preventDefault();
        setIsPlaying(false);
        jumpToPly(currentPly + 1);
      } else if (e.key === 'ArrowLeft') {
        e.preventDefault();
        setIsPlaying(false);
        jumpToPly(currentPly - 1);
      } else if (e.key === 'Home') {
        e.preventDefault();
        setIsPlaying(false);
        jumpToPly(0, false);
      } else if (e.key === 'End') {
        e.preventDefault();
        setIsPlaying(false);
        jumpToPly(review.moves.length);
      } else if (e.key === ' ') {
        e.preventDefault();
        setPreview(null);
        setIsPlaying((p) => !p);
      } else if (e.key.toLowerCase() === 'f') {
        setOrientation((o) => (o === 'white' ? 'black' : 'white'));
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [review, currentPly, jumpToPly]);

  const handleAnalyze = async (opts: {
    pgn: string;
    depth: number;
    useGemini: boolean;
    source: 'pgn' | 'chesscom';
    gameUrl?: string;
  }) => {
    setAnalyzing(true);
    setError(null);
    setProgress({ stage: 'engine_start', current: 0, total: 1, percent: 3 });
    try {
      const result = await analyzeGameStream(
        {
          pgn: opts.pgn,
          depth: opts.depth,
          useGemini: opts.useGemini,
          lang,
          source: opts.source,
          gameUrl: opts.gameUrl,
        },
        (p) => setProgress(p)
      );
      setReview(result);
      setCurrentPly(0);
      setOrientation('white');
      setRightTab('summary');
      setIsPlaying(false);
      setPreview(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setAnalyzing(false);
    }
  };

  const handleBatchAnalyze = async (opts: {
    username: string;
    games: ChessComGameSummary[];
    depth: number;
    useGemini: boolean;
    filterTimeClass: string;
  }) => {
    const controller = new AbortController();
    batchAbortRef.current = controller;
    setBatchAnalyzing(true);
    setError(null);
    setBatchPdfError(null);
    setBatchProgress({
      stage: 'analyzing',
      game_index: 0,
      total_games: opts.games.length,
      game_percent: 0,
      overall_percent: 2,
      cached_hits: 0,
      label: opts.username,
    });
    try {
      const rep = await analyzeBatchStream(
        { ...opts, lang },
        (p) => setBatchProgress(p),
        controller.signal
      );
      setReview(null);
      setBatchReport(rep);
    } catch (err) {
      if ((err as Error).name !== 'AbortError') {
        setError(err instanceof Error ? err.message : String(err));
      }
    } finally {
      setBatchAnalyzing(false);
      batchAbortRef.current = null;
    }
  };

  const handleCancelBatch = () => {
    batchAbortRef.current?.abort();
  };

  const handleDownloadBatchPdf = async () => {
    if (!batchReport) return;
    setBatchPdfLoading(true);
    setBatchPdfError(null);
    try {
      await downloadBatchReportPdf({
        batchId: batchReport.batch_id,
        username: batchReport.username,
        gameCount: batchReport.game_count,
        lang,
      });
    } catch (err) {
      setBatchPdfError(err instanceof Error ? err.message : String(err));
    } finally {
      setBatchPdfLoading(false);
    }
  };

  const handleOpenHistory = async () => {
    setHistoryOpen(true);
    const [items, bItems] = await Promise.all([fetchHistory(), fetchBatchHistory()]);
    setHistoryItems(items);
    setBatchHistoryItems(bItems);
  };

  const handleLoadHistory = async (gameId: string, ply = 0) => {
    try {
      const loaded = await fetchReviewById(gameId);
      setBatchReport(null);
      setReview(loaded);
      setCurrentPly(ply);
      setRightTab('summary');
      setIsPlaying(false);
      setPreview(null);
      setHistoryOpen(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  const handleLoadBatchHistory = async (batchId: string) => {
    try {
      const loaded = await fetchBatchById(batchId);
      setReview(null);
      setBatchReport(loaded);
      setHistoryOpen(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  const handleShowLine = (mode: 'best' | 'reply') => {
    if (!currentMove) return;
    setIsPlaying(false);
    const startFen = mode === 'best' ? currentMove.fen_before : currentMove.fen_after;
    const ucis = mode === 'best' ? currentMove.pv_best_uci : currentMove.pv_after_uci;
    const sans = mode === 'best' ? currentMove.pv_best_san : currentMove.pv_after_san;
    const pv = buildLinePreview(startFen, ucis, sans, mode);
    if (pv) {
      setPreview(pv);
      if (soundEnabled) playMoveSound({});
    }
  };

  const handleAskGemini = async (question?: string) => {
    if (!review || !currentMove) return;
    setAskingGemini(true);
    setCoachError(null);
    try {
      const res = await askCoachExplain({
        gameId: review.game_id,
        ply: currentMove.ply,
        lang,
        question,
      });
      if (res.error) {
        setCoachError(res.error);
      }
      if (res.source === 'gemini') {
        setReview((prev) => {
          if (!prev) return prev;
          const updatedMoves = prev.moves.map((m) =>
            m.ply === res.ply
              ? { ...m, explanation: res.explanation, coach_source: 'gemini' as const }
              : m
          );
          return {
            ...prev,
            moves: updatedMoves,
            gemini_used: true,
            gemini_model: res.model ?? prev.gemini_model,
          };
        });
      }
    } catch (err) {
      setCoachError(err instanceof Error ? err.message : String(err));
    } finally {
      setAskingGemini(false);
    }
  };

  const handleDownloadReport = async (side: Side) => {
    if (!review) return;
    setReportLoadingSide(side);
    setReportError(null);
    try {
      const playerName =
        side === 'white' ? review.metadata.white : review.metadata.black;
      await downloadPlayerReportPdf({
        gameId: review.game_id,
        side,
        lang,
        playerName,
      });
    } catch (err) {
      setReportError(err instanceof Error ? err.message : String(err));
    } finally {
      setReportLoadingSide(null);
    }
  };

  const jumpPrevKey = () => {
    if (!review || !review.key_moment_plies.length) return;
    const prev = [...review.key_moment_plies].reverse().find((p) => p < currentPly);
    if (prev !== undefined) {
      setIsPlaying(false);
      jumpToPly(prev);
    }
  };

  const jumpNextKey = () => {
    if (!review || !review.key_moment_plies.length) return;
    const next = review.key_moment_plies.find((p) => p > currentPly);
    if (next !== undefined) {
      setIsPlaying(false);
      jumpToPly(next);
    }
  };

  const topPlayer = orientation === 'white' ? 'black' : 'white';
  const bottomPlayer = orientation;

  const renderPlayerStrip = (side: Side) => {
    if (!review) return null;
    const name = side === 'white' ? review.metadata.white : review.metadata.black;
    const elo = side === 'white' ? review.metadata.white_elo : review.metadata.black_elo;
    const acc = side === 'white' ? review.summary_white.accuracy : review.summary_black.accuracy;
    return (
      <div className="flex items-center justify-between px-1 py-1.5 text-xs">
        <div className="flex items-center gap-2 min-w-0">
          <span
            className={`w-3.5 h-3.5 rounded-sm border ${
              side === 'white'
                ? 'bg-[#f0ede6] border-[#c2bfb6]'
                : 'bg-[#1c1b18] border-[#524f47]'
            }`}
          />
          <span className="font-bold text-white truncate">{name}</span>
          {elo && <span className="text-[#969289] font-mono">({elo})</span>}
        </div>
        <span className="font-mono font-bold text-[#c9c5bc] bg-[#2b2925] px-2 py-0.5 rounded border border-[#3a3731]">
          {acc.toFixed(1)}%
        </span>
      </div>
    );
  };

  return (
    <div className="min-h-screen flex flex-col bg-[#21201d] text-[#e8e6e1]">
      <TopBar
        lang={lang}
        onLangChange={setLang}
        config={config}
        hasReview={Boolean(review || batchReport)}
        onNewAnalysis={() => {
          setIsPlaying(false);
          setPreview(null);
          setReview(null);
          setBatchReport(null);
          setError(null);
        }}
        onOpenHistory={handleOpenHistory}
      />

      {batchReport ? (
        <main className="flex-1">
          <BatchReportView
            report={batchReport}
            lang={lang}
            onDownloadPdf={handleDownloadBatchPdf}
            downloadingPdf={batchPdfLoading}
            pdfError={batchPdfError}
            onOpenGame={(gid, ply) => handleLoadHistory(gid, ply ?? 0)}
          />
        </main>
      ) : !review ? (
        <main className="flex-1">
          <InputPanel
            lang={lang}
            config={config}
            analyzing={analyzing}
            progress={progress}
            batchAnalyzing={batchAnalyzing}
            batchProgress={batchProgress}
            error={error}
            onAnalyze={handleAnalyze}
            onBatchAnalyze={handleBatchAnalyze}
            onCancelBatch={handleCancelBatch}
          />
        </main>
      ) : (
        <main className="flex-1 max-w-[1260px] w-full mx-auto px-3 sm:px-5 py-4 grid grid-cols-1 lg:grid-cols-[minmax(0,1fr)_400px] gap-4 items-start">
          {/* LEFT: Board + EvalBar + EvalGraph */}
          <div className="flex flex-col gap-1.5 max-w-[680px] w-full mx-auto">
            {renderPlayerStrip(topPlayer)}
            <div className="flex items-stretch gap-2">
              <EvalBar
                winPctWhite={currentEval.winWhite}
                evalCp={currentEval.cp}
                mate={currentEval.mate}
                orientation={orientation}
              />
              <div className="flex-1 min-w-0">
                <ChessBoardView
                  fen={currentFen}
                  orientation={orientation}
                  currentMove={currentMove}
                  previewMoveUci={preview ? preview.ucis[preview.step - 1] : null}
                  showBadge={currentPly > 0}
                  showBestArrow={true}
                />
              </div>
            </div>
            {renderPlayerStrip(bottomPlayer)}

            <div className="pt-1">
              <EvalGraph
                moves={review.moves}
                currentPly={currentPly}
                onSelectPly={(p) => {
                  setIsPlaying(false);
                  jumpToPly(p);
                }}
                lang={lang}
              />
            </div>
          </div>

          {/* RIGHT: Coach Card + Summary / Moves Tabs + Playback Controls */}
          <div className="flex flex-col gap-3 lg:sticky lg:top-16">
            <CoachCard
              move={currentMove}
              lang={lang}
              geminiEnabled={Boolean(config?.gemini_enabled)}
              isPreviewingLine={Boolean(preview)}
              previewLabel={
                preview
                  ? preview.sans.slice(0, preview.step).join(' ')
                  : undefined
              }
              onShowLine={handleShowLine}
              onExitPreview={() => setPreview(null)}
              onAskGemini={handleAskGemini}
              askingGemini={askingGemini}
              coachError={coachError}
            />

            <ReviewControls
              lang={lang}
              currentPly={currentPly}
              totalPlies={review.moves.length}
              isPlaying={isPlaying}
              autoPauseKey={autoPauseKey}
              soundEnabled={soundEnabled}
              speedMs={speedMs}
              onFirst={() => {
                setIsPlaying(false);
                jumpToPly(0, false);
              }}
              onPrev={() => {
                setIsPlaying(false);
                jumpToPly(currentPly - 1);
              }}
              onNext={() => {
                setIsPlaying(false);
                jumpToPly(currentPly + 1);
              }}
              onLast={() => {
                setIsPlaying(false);
                jumpToPly(review.moves.length);
              }}
              onTogglePlay={() => {
                setPreview(null);
                if (currentPly >= review.moves.length) {
                  setCurrentPly(0);
                  setIsPlaying(true);
                } else {
                  setIsPlaying((p) => !p);
                }
              }}
              onFlip={() => setOrientation((o) => (o === 'white' ? 'black' : 'white'))}
              onToggleAutoPause={() => setAutoPauseKey((v) => !v)}
              onToggleSound={() => setSoundEnabled((v) => !v)}
              onSpeedChange={setSpeedMs}
              onPrevKey={jumpPrevKey}
              onNextKey={jumpNextKey}
            />

            {/* Summary / Moves Tabs */}
            <div className="grid grid-cols-2 bg-[#2b2925] border border-[#3a3731] rounded-xl p-1">
              <button
                onClick={() => setRightTab('summary')}
                className={`py-1.5 rounded-lg text-xs font-bold transition ${
                  rightTab === 'summary'
                    ? 'bg-[#3e3b35] text-white'
                    : 'text-[#9e9a91] hover:text-white'
                }`}
              >
                {t(lang, 'summaryTab')}
              </button>
              <button
                onClick={() => setRightTab('moves')}
                className={`py-1.5 rounded-lg text-xs font-bold transition ${
                  rightTab === 'moves'
                    ? 'bg-[#3e3b35] text-white'
                    : 'text-[#9e9a91] hover:text-white'
                }`}
              >
                {t(lang, 'movesTab')} ({review.moves.length})
              </button>
            </div>

            {rightTab === 'summary' ? (
              <SummaryPanel
                review={review}
                lang={lang}
                onJumpToPly={(p) => {
                  setIsPlaying(false);
                  jumpToPly(p);
                }}
                onStartWatching={() => {
                  setPreview(null);
                  if (currentPly >= review.moves.length) setCurrentPly(0);
                  setIsPlaying(true);
                }}
                onDownloadReport={handleDownloadReport}
                reportLoadingSide={reportLoadingSide}
                reportError={reportError}
              />
            ) : (
              <MoveList
                moves={review.moves}
                currentPly={currentPly}
                onSelectPly={(p) => {
                  setIsPlaying(false);
                  jumpToPly(p);
                }}
              />
            )}
          </div>
        </main>
      )}

      {/* History Drawer Modal */}
      {historyOpen && (
        <div
          className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4"
          onClick={() => setHistoryOpen(false)}
        >
          <div
            className="w-full max-w-lg bg-[#2b2925] border border-[#3f3c36] rounded-2xl shadow-2xl overflow-hidden"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between px-4 py-3 border-b border-[#3a3731]">
              <h2 className="font-bold text-sm text-white">{t(lang, 'history')}</h2>
              <button
                onClick={() => setHistoryOpen(false)}
                className="p-1 rounded hover:bg-[#3a3832] text-[#a9a59c]"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="grid grid-cols-2 border-b border-[#3a3731] bg-[#24231f]">
              <button
                onClick={() => setHistoryTab('single')}
                className={`py-2 text-xs font-bold transition ${
                  historyTab === 'single'
                    ? 'text-white border-b-2 border-[#81b64c]'
                    : 'text-[#9c988f] hover:text-white'
                }`}
              >
                {t(lang, 'historySingleTab')} ({historyItems.length})
              </button>
              <button
                onClick={() => setHistoryTab('batch')}
                className={`py-2 text-xs font-bold transition ${
                  historyTab === 'batch'
                    ? 'text-white border-b-2 border-[#26c2a3]'
                    : 'text-[#9c988f] hover:text-white'
                }`}
              >
                {t(lang, 'historyBatchTab')} ({batchHistoryItems.length})
              </button>
            </div>
            <div className="max-h-[60vh] overflow-y-auto p-3 space-y-2">
              {historyTab === 'single' ? (
                historyItems.length === 0 ? (
                  <div className="text-center text-xs text-[#9c988f] py-8">
                    {t(lang, 'noHistory')}
                  </div>
                ) : (
                  historyItems.map((item) => (
                    <button
                      key={item.game_id}
                      onClick={() => handleLoadHistory(item.game_id)}
                      className="w-full text-left p-3 rounded-xl bg-[#21201d] hover:bg-[#32302b] border border-[#36342f] transition"
                    >
                      <div className="flex items-center justify-between gap-2 text-xs font-bold text-white">
                        <span className="truncate">
                          {item.white} vs {item.black}
                        </span>
                        <span className="font-mono text-[#c5c1b8]">{item.result}</span>
                      </div>
                      <div className="flex items-center justify-between text-[11px] text-[#9c988f] mt-1">
                        <span>
                          {item.opening_name || 'Standard'} • d={item.depth}
                        </span>
                        <span className="font-mono">
                          {item.accuracy_white.toFixed(1)}% / {item.accuracy_black.toFixed(1)}%
                        </span>
                      </div>
                    </button>
                  ))
                )
              ) : batchHistoryItems.length === 0 ? (
                <div className="text-center text-xs text-[#9c988f] py-8">
                  {t(lang, 'noBatchHistory')}
                </div>
              ) : (
                batchHistoryItems.map((b) => (
                  <button
                    key={b.batch_id}
                    onClick={() => handleLoadBatchHistory(b.batch_id)}
                    className="w-full text-left p-3 rounded-xl bg-[#21201d] hover:bg-[#23332e] border border-[#36342f] transition"
                  >
                    <div className="flex items-center justify-between gap-2 text-xs font-bold text-white">
                      <span className="truncate">
                        {b.username} — {b.game_count}{' '}
                        {lang === 'tr' ? 'maç' : 'games'}
                      </span>
                      <span className="font-mono text-[#26c2a3]">
                        {b.avg_accuracy.toFixed(1)}%
                      </span>
                    </div>
                    <div className="flex items-center justify-between text-[11px] text-[#9c988f] mt-1">
                      <span className="capitalize">{b.filter_time_class}</span>
                      <span className="font-mono">{b.win_rate.toFixed(0)}% score</span>
                    </div>
                  </button>
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
