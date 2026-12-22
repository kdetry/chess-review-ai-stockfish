import React, { useState } from 'react';
import { Sparkles, PlayCircle, RotateCcw, Send, Loader2 } from 'lucide-react';
import { Lang, MoveAnalysis } from '../types';
import { CLASSIFICATION_STYLES, formatEval, t } from '../i18n';

interface CoachCardProps {
  move: MoveAnalysis | null;
  lang: Lang;
  geminiEnabled: boolean;
  isPreviewingLine: boolean;
  previewLabel?: string;
  onShowLine: (mode: 'best' | 'reply') => void;
  onExitPreview: () => void;
  onAskGemini: (question?: string) => Promise<void>;
  askingGemini: boolean;
  coachError?: string | null;
}

export const CoachCard: React.FC<CoachCardProps> = ({
  move,
  lang,
  geminiEnabled,
  isPreviewingLine,
  previewLabel,
  onShowLine,
  onExitPreview,
  onAskGemini,
  askingGemini,
  coachError,
}) => {
  const [question, setQuestion] = useState('');

  if (!move) {
    return (
      <div className="rounded-xl bg-[#2b2925] border border-[#3a3731] p-4 flex items-center gap-3">
        <div className="w-9 h-9 rounded-full bg-[#3a3731] flex items-center justify-center text-lg">
          ♟
        </div>
        <div>
          <div className="text-sm font-bold text-white">{t(lang, 'startPos')}</div>
          <div className="text-xs text-[#a5a198] mt-0.5">{t(lang, 'startPrompt')}</div>
        </div>
      </div>
    );
  }

  const st = CLASSIFICATION_STYLES[move.classification];
  const isBad =
    move.classification === 'inaccuracy' ||
    move.classification === 'mistake' ||
    move.classification === 'miss' ||
    move.classification === 'blunder';

  const handleAsk = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!question.trim()) return;
    await onAskGemini(question.trim());
    setQuestion('');
  };

  return (
    <div
      className="rounded-xl bg-[#2b2925] border p-3.5 space-y-2.5 transition-colors"
      style={{ borderColor: isBad ? `${st.color}66` : '#3a3731' }}
    >
      {/* Header */}
      <div className="flex items-start justify-between gap-2">
        <div className="flex items-center gap-2.5 min-w-0">
          <div
            className="w-8 h-8 rounded-full flex items-center justify-center text-white font-extrabold text-sm shrink-0 shadow"
            style={{ backgroundColor: st.bg }}
          >
            {st.symbol}
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="font-mono font-bold text-sm text-white">
                {move.move_number}.{move.side === 'black' ? '..' : ''} {move.san}
              </span>
              <span className="text-xs font-bold" style={{ color: st.color }}>
                {st.label[lang]}
              </span>
              {(() => {
                const mm = move.tactics.find(
                  (fact) => fact.tag === 'missed_mate' && fact.value_diff
                );
                if (!mm) return null;
                return (
                  <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-[#ca3431] text-white">
                    {lang === 'tr'
                      ? `M#${mm.value_diff} Kaçırıldı`
                      : `Missed M#${mm.value_diff}`}
                  </span>
                );
              })()}
            </div>
            <div className="text-[11px] font-mono text-[#a29e95] flex items-center gap-2">
              <span>
                {formatEval(move.eval_before_cp, move.mate_before)} →{' '}
                {formatEval(move.eval_after_cp, move.mate_after)}
              </span>
              {move.win_pct_loss >= 3 && (
                <span className="text-[#ee6a50]">
                  -{move.win_pct_loss.toFixed(1)}%
                </span>
              )}
            </div>
          </div>
        </div>

        <span
          className={`shrink-0 text-[10px] px-2 py-0.5 rounded-full font-medium flex items-center gap-1 ${
            move.coach_source === 'gemini'
              ? 'bg-[#26c2a3]/15 text-[#26c2a3] border border-[#26c2a3]/30'
              : 'bg-[#36342f] text-[#a9a59c]'
          }`}
        >
          {move.coach_source === 'gemini' && <Sparkles className="w-2.5 h-2.5" />}
          {move.coach_source === 'gemini'
            ? t(lang, 'geminiSource')
            : t(lang, 'ruleSource')}
        </span>
      </div>

      {/* Explanation text */}
      <p className="text-[13px] leading-relaxed text-[#edeae2]">
        {move.explanation[lang]}
      </p>

      {/* Best move & PV hint */}
      {isBad && move.best_move_san && move.best_move_san !== move.san && (
        <div className="text-xs bg-[#21201d] rounded-lg px-2.5 py-1.5 flex items-center justify-between gap-2 border border-[#35332e]">
          <span className="text-[#a5a198]">{t(lang, 'bestMoveWas')}:</span>
          <span className="font-mono font-bold text-[#81b64c]">
            {move.pv_best_san.slice(0, 4).join(' ')}
          </span>
        </div>
      )}

      {/* Interactive Show Moves buttons */}
      <div className="flex flex-wrap items-center gap-2 pt-0.5">
        {isPreviewingLine ? (
          <button
            onClick={onExitPreview}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#81b64c] text-[#141411] text-xs font-bold hover:bg-[#91c45c] transition"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            {t(lang, 'exitPreview')}
            {previewLabel ? ` (${previewLabel})` : ''}
          </button>
        ) : (
          <>
            {move.pv_best_uci.length > 0 && move.best_move_uci !== move.uci && (
              <button
                onClick={() => onShowLine('best')}
                className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-[#344028] hover:bg-[#3f4e30] border border-[#81b64c]/40 text-[#b6e084] text-xs font-semibold transition"
              >
                <PlayCircle className="w-3.5 h-3.5" />
                {t(lang, 'showBestLine')}
              </button>
            )}
            {isBad && move.pv_after_uci.length > 0 && (
              <button
                onClick={() => onShowLine('reply')}
                className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-[#422a27] hover:bg-[#52332f] border border-[#fa412d]/40 text-[#ff9d92] text-xs font-semibold transition"
              >
                <PlayCircle className="w-3.5 h-3.5" />
                {t(lang, 'showReply')}
              </button>
            )}
          </>
        )}

        {geminiEnabled && move.coach_source !== 'gemini' && (
          <button
            onClick={() => onAskGemini()}
            disabled={askingGemini}
            className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-[#1d3935] hover:bg-[#234843] border border-[#26c2a3]/40 text-[#66e3cb] text-xs font-semibold transition disabled:opacity-60"
          >
            {askingGemini ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <Sparkles className="w-3.5 h-3.5" />
            )}
            {askingGemini ? t(lang, 'askingGemini') : t(lang, 'askGemini')}
          </button>
        )}
      </div>

      {/* Optional follow-up question to Gemini */}
      {geminiEnabled && (
        <form onSubmit={handleAsk} className="flex items-center gap-1.5 pt-1">
          <input
            type="text"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder={t(lang, 'askPlaceholder')}
            className="flex-1 bg-[#21201d] border border-[#3a3731] focus:border-[#26c2a3] rounded-lg px-2.5 py-1.5 text-xs text-white placeholder-[#78746c] outline-none"
          />
          <button
            type="submit"
            disabled={askingGemini || !question.trim()}
            className="px-2.5 py-1.5 rounded-lg bg-[#26c2a3] hover:bg-[#2ed4b3] text-[#112420] text-xs font-bold disabled:opacity-40 transition flex items-center gap-1"
          >
            {askingGemini ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <Send className="w-3.5 h-3.5" />
            )}
          </button>
        </form>
      )}

      {coachError && (
        <div className="text-[11px] text-[#ff9d92] bg-[#422a27]/60 rounded-lg px-2.5 py-1.5">
          {coachError}
        </div>
      )}
    </div>
  );
};
