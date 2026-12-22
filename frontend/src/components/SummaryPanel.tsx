import React from 'react';
import { Sparkles, Play, ArrowRight, FileDown, Loader2 } from 'lucide-react';
import { Classification, GameReview, Lang, Side } from '../types';
import {
  CLASSIFICATION_ORDER,
  CLASSIFICATION_STYLES,
  t,
} from '../i18n';

interface SummaryPanelProps {
  review: GameReview;
  lang: Lang;
  onJumpToPly: (ply: number) => void;
  onStartWatching: () => void;
  onDownloadReport: (side: Side) => void;
  reportLoadingSide: Side | null;
  reportError?: string | null;
}

export const SummaryPanel: React.FC<SummaryPanelProps> = ({
  review,
  lang,
  onJumpToPly,
  onStartWatching,
  onDownloadReport,
  reportLoadingSide,
  reportError,
}) => {
  const { summary_white: sw, summary_black: sb, metadata } = review;

  const visibleRows: Classification[] = CLASSIFICATION_ORDER.filter(
    (c) =>
      sw.counts[c] > 0 ||
      sb.counts[c] > 0 ||
      ['brilliant', 'great', 'best', 'inaccuracy', 'mistake', 'miss', 'blunder'].includes(c)
  );

  return (
    <div className="space-y-3.5">
      {/* Players & Accuracy header */}
      <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-2 bg-[#2b2925] border border-[#3a3731] rounded-xl p-3">
        <div className="text-center">
          <div className="text-xs font-semibold text-[#e8e6e1] truncate">
            {metadata.white}
          </div>
          {metadata.white_elo && (
            <div className="text-[10px] text-[#9c988f]">{metadata.white_elo}</div>
          )}
          <div className="mt-1.5 inline-flex items-center justify-center px-3 py-1 rounded-lg bg-[#f0ede6] text-[#1c1b18] text-lg font-extrabold font-mono shadow-sm">
            {sw.accuracy.toFixed(1)}
          </div>
          <div className="mt-1 text-[10px] text-[#a6a299]">
            ~{sw.estimated_elo} Elo
          </div>
        </div>

        <div className="text-center px-1">
          <div className="text-[10px] uppercase tracking-wider text-[#8e8a81] font-semibold">
            {t(lang, 'accuracy')}
          </div>
          <div className="text-xs font-mono text-[#c5c1b8] mt-1 font-bold">
            {metadata.result}
          </div>
          <div className="text-[10px] text-[#7e7a72] mt-1">
            d={review.depth}
          </div>
        </div>

        <div className="text-center">
          <div className="text-xs font-semibold text-[#e8e6e1] truncate">
            {metadata.black}
          </div>
          {metadata.black_elo && (
            <div className="text-[10px] text-[#9c988f]">{metadata.black_elo}</div>
          )}
          <div className="mt-1.5 inline-flex items-center justify-center px-3 py-1 rounded-lg bg-[#181715] border border-[#4a4740] text-[#f0ede6] text-lg font-extrabold font-mono shadow-sm">
            {sb.accuracy.toFixed(1)}
          </div>
          <div className="mt-1 text-[10px] text-[#a6a299]">
            ~{sb.estimated_elo} Elo
          </div>
        </div>
      </div>

      {/* Opening & Coach Overview */}
      {(metadata.opening_name || review.coach_overview) && (
        <div className="bg-[#2b2925] border border-[#3a3731] rounded-xl p-3 space-y-2">
          {metadata.opening_name && (
            <div className="text-[11px] text-[#c9a676] font-semibold flex items-center gap-1.5">
              <span>{metadata.opening_eco || 'ECO'}</span>
              <span>•</span>
              <span className="truncate">{metadata.opening_name}</span>
            </div>
          )}
          {review.coach_overview && (
            <p className="text-xs leading-relaxed text-[#dedbd4]">
              {review.coach_overview[lang]}
            </p>
          )}
          <div className="flex items-center justify-between pt-0.5">
            <span className="text-[10px] flex items-center gap-1 text-[#99958c]">
              {review.coach_overview_source === 'gemini' ? (
                <>
                  <Sparkles className="w-3 h-3 text-[#26c2a3]" />
                  <span className="text-[#26c2a3] font-medium">
                    {t(lang, 'geminiSource')}
                  </span>
                </>
              ) : (
                <span>{t(lang, 'ruleSource')}</span>
              )}
            </span>
            <button
              onClick={onStartWatching}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#81b64c] hover:bg-[#91c45c] text-[#141411] text-xs font-bold transition"
            >
              <Play className="w-3 h-3 fill-current" />
              {t(lang, 'watchReview')}
            </button>
          </div>
        </div>
      )}

      {/* Personalized Player PDF Report Buttons */}
      <div className="bg-[#2b2925] border border-[#3a3731] rounded-xl p-3 space-y-2">
        <div className="text-[11px] font-semibold uppercase tracking-wider text-[#26c2a3] flex items-center gap-1.5">
          <FileDown className="w-3.5 h-3.5" />
          {t(lang, 'pdfReportTitle')}
        </div>
        {(['white', 'black'] as Side[]).map((side) => {
          const name = side === 'white' ? metadata.white : metadata.black;
          const isLoading = reportLoadingSide === side;
          const isOtherLoading = reportLoadingSide !== null && !isLoading;
          return (
            <button
              key={side}
              disabled={isLoading || isOtherLoading}
              onClick={() => onDownloadReport(side)}
              className="w-full flex items-center justify-between gap-2 px-3 py-2 rounded-lg bg-[#21201d] hover:bg-[#32302b] border border-[#3f3c36] hover:border-[#26c2a3]/60 disabled:opacity-55 text-left transition"
            >
              <div className="flex items-center gap-2 min-w-0">
                <span
                  className={`w-3 h-3 rounded-sm shrink-0 border ${
                    side === 'white'
                      ? 'bg-[#f0ede6] border-[#c2bfb6]'
                      : 'bg-[#181715] border-[#524f47]'
                  }`}
                />
                <span className="text-xs text-[#e8e6e1] truncate">
                  {isLoading ? (
                    <span className="text-[#26c2a3] font-medium">
                      {t(lang, 'pdfGenerating')}
                    </span>
                  ) : (
                    <>
                      <strong className="text-white">{name}</strong>{' '}
                      <span className="text-[#a8a49b]">
                        {t(lang, 'pdfForSuffix')}
                      </span>
                    </>
                  )}
                </span>
              </div>
              {isLoading ? (
                <Loader2 className="w-4 h-4 text-[#26c2a3] animate-spin shrink-0" />
              ) : (
                <FileDown className="w-4 h-4 text-[#26c2a3] shrink-0" />
              )}
            </button>
          );
        })}
        {reportError && (
          <div className="text-[11px] text-[#ff9d92] bg-[#422a27]/70 rounded-lg px-2.5 py-1.5">
            {reportError}
          </div>
        )}
      </div>

      {/* Missed Forced Mates Summary */}
      {((sw.missed_mates?.length ?? 0) > 0 || (sb.missed_mates?.length ?? 0) > 0) && (
        <div className="bg-[#382321] border border-[#fa412d]/45 rounded-xl p-3 space-y-2">
          <div className="text-[11px] font-bold uppercase tracking-wider text-[#ff9d92] flex items-center justify-between">
            <span>{t(lang, 'missedMatesTitle')}</span>
            <span className="font-mono text-white bg-[#ca3431] px-1.5 py-0.5 rounded text-[10px]">
              {(sw.missed_mates?.length ?? 0) + (sb.missed_mates?.length ?? 0)}
            </span>
          </div>
          {([
            { label: metadata.white, items: sw.missed_mates ?? [] },
            { label: metadata.black, items: sb.missed_mates ?? [] },
          ] as const)
            .filter((g) => g.items.length > 0)
            .map((group) => (
              <div key={group.label} className="space-y-1">
                <div className="text-[11px] text-[#f0d8d5] font-semibold">
                  {group.label}:{' '}
                  <span className="text-[#ff9d92]">
                    {lang === 'tr'
                      ? `${group.items.length} kaçan zorunlu mat`
                      : `${group.items.length} missed forced mate`}
                  </span>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {group.items.map((mm) => (
                    <button
                      key={mm.ply}
                      onClick={() => onJumpToPly(mm.ply)}
                      className="flex items-center gap-1.5 px-2 py-1 rounded-md bg-[#241918] hover:bg-[#492a27] border border-[#fa412d]/35 text-[11px] font-mono transition"
                      title={
                        mm.best_move_san
                          ? `${t(lang, 'bestMoveWas')}: ${mm.pv_best_san.join(' ')}`
                          : undefined
                      }
                    >
                      <span className="bg-[#ca3431] text-white font-extrabold text-[9px] px-1 py-0.5 rounded">
                        M#{mm.mate_in}
                      </span>
                      <span className="text-[#f5ecea]">
                        {mm.move_number}
                        {mm.side === 'black' ? '...' : '.'} {mm.played_san}
                      </span>
                      {mm.best_move_san && (
                        <span className="text-[#81b64c]">→ {mm.best_move_san}</span>
                      )}
                    </button>
                  ))}
                </div>
              </div>
            ))}
        </div>
      )}

      {/* Classification Breakdown Table (Chess.com style) */}
      <div className="bg-[#2b2925] border border-[#3a3731] rounded-xl overflow-hidden">
        <div className="divide-y divide-[#34322d]">
          {visibleRows.map((cls) => {
            const st = CLASSIFICATION_STYLES[cls];
            const wc = sw.counts[cls] || 0;
            const bc = sb.counts[cls] || 0;
            return (
              <div
                key={cls}
                className="grid grid-cols-[1fr_56px_1fr] items-center px-3 py-1.5 text-xs hover:bg-[#32302b] transition"
              >
                <div className="flex items-center gap-2">
                  <span
                    className="font-mono font-bold text-sm"
                    style={{ color: wc > 0 ? st.color : '#68655e' }}
                  >
                    {wc}
                  </span>
                  <span className="text-[#b8b4ab] text-[11px] truncate">
                    {st.label[lang]}
                  </span>
                </div>

                <div className="flex justify-center">
                  <span
                    className="w-6 h-6 rounded-full flex items-center justify-center text-[11px] font-extrabold text-white shadow-sm"
                    style={{ backgroundColor: st.bg }}
                  >
                    {st.symbol}
                  </span>
                </div>

                <div className="flex items-center justify-end gap-2">
                  <span
                    className="font-mono font-bold text-sm"
                    style={{ color: bc > 0 ? st.color : '#68655e' }}
                  >
                    {bc}
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Key Turning Points quick jump chips */}
      {review.key_moment_plies.length > 0 && (
        <div className="bg-[#2b2925] border border-[#3a3731] rounded-xl p-3">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-[#9c988f] mb-2">
            {t(lang, 'keyMoments')} ({review.key_moment_plies.length})
          </div>
          <div className="flex flex-wrap gap-1.5">
            {review.key_moment_plies.slice(0, 12).map((ply) => {
              const mv = review.moves[ply - 1];
              if (!mv) return null;
              const st = CLASSIFICATION_STYLES[mv.classification];
              return (
                <button
                  key={ply}
                  onClick={() => onJumpToPly(ply)}
                  className="flex items-center gap-1 px-2 py-1 rounded-md bg-[#21201d] hover:bg-[#3a3832] border border-[#3c3933] text-[11px] font-mono transition"
                >
                  <span
                    className="w-4 h-4 rounded-full flex items-center justify-center text-[9px] font-extrabold text-white"
                    style={{ backgroundColor: st.bg }}
                  >
                    {st.symbol}
                  </span>
                  <span className="text-[#e8e6e1]">
                    {mv.move_number}.{mv.side === 'black' ? '..' : ''}
                    {mv.san}
                  </span>
                  <ArrowRight className="w-2.5 h-2.5 text-[#757168]" />
                </button>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
};
