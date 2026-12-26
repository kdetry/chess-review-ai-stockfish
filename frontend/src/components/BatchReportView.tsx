import React from 'react';
import {
  FileDown,
  Loader2,
  Sparkles,
  TrendingUp,
  TrendingDown,
  ArrowUpRight,
  CheckCircle2,
  AlertTriangle,
} from 'lucide-react';
import { BatchReport, Lang } from '../types';
import { CLASSIFICATION_STYLES, formatEval, t } from '../i18n';

interface BatchReportViewProps {
  report: BatchReport;
  lang: Lang;
  onDownloadPdf: () => void;
  downloadingPdf: boolean;
  pdfError?: string | null;
  onOpenGame: (gameId: string, ply?: number) => void;
}

const TACTIC_LABELS: Record<Lang, Record<string, string>> = {
  tr: {
    hangs_moved_piece: 'Oynanan taşı korumasız bırakma',
    hangs_other_piece: 'Başka taşı savunmasız bırakma',
    allows_fork: 'Çatala düşme',
    missed_fork: 'Kaçırılan çatal',
    missed_free_piece: 'Kaçırılan boşta taş',
    loses_material: 'Materyal kaybı',
    missed_mate: 'Kaçırılan zorunlu mat',
    allows_mate: 'Rakibe mat şansı verme',
  },
  en: {
    hangs_moved_piece: 'Moved piece left hanging',
    hangs_other_piece: 'Other piece left undefended',
    allows_fork: 'Allowed opponent fork',
    missed_fork: 'Missed fork tactic',
    missed_free_piece: 'Missed free piece',
    loses_material: 'Tactical material loss',
    missed_mate: 'Missed forced mate',
    allows_mate: 'Allowed forced mate',
  },
};

const PHASE_LABELS: Record<Lang, Record<string, string>> = {
  tr: { opening: 'Açılış', middlegame: 'Orta Oyun', endgame: 'Oyun Sonu' },
  en: { opening: 'Opening', middlegame: 'Middlegame', endgame: 'Endgame' },
};

export const BatchReportView: React.FC<BatchReportViewProps> = ({
  report,
  lang,
  onDownloadPdf,
  downloadingPdf,
  pdfError,
  onOpenGame,
}) => {
  const isTr = lang === 'tr';
  const pts = report.game_points;
  const maxTactic = Math.max(...report.tactic_profile.map((x) => x.count), 1);

  // Trend chart SVG geometry
  const W = 720;
  const H = 180;
  const padL = 38;
  const padR = 18;
  const padT = 16;
  const padB = 26;
  const iw = W - padL - padR;
  const ih = H - padT - padB;
  const xFor = (i: number) => padL + (pts.length <= 1 ? iw / 2 : (i / (pts.length - 1)) * iw);
  const yFor = (acc: number) => padT + (1 - Math.max(0, Math.min(100, acc)) / 100) * ih;
  const lineD = pts
    .map((g, i) => `${i === 0 ? 'M' : 'L'} ${xFor(i).toFixed(1)} ${yFor(g.accuracy).toFixed(1)}`)
    .join(' ');
  const areaD = pts.length
    ? `${lineD} L ${xFor(pts.length - 1).toFixed(1)} ${yFor(0).toFixed(1)} L ${xFor(0).toFixed(1)} ${yFor(0).toFixed(1)} Z`
    : '';

  return (
    <div className="max-w-6xl mx-auto px-4 py-6 space-y-5">
      {/* Header Hero */}
      <div className="rounded-2xl bg-gradient-to-br from-[#232b1c] to-[#1d1c19] border border-[#3d4732] p-5 flex flex-wrap items-center justify-between gap-4 shadow-xl">
        <div className="space-y-1 min-w-0">
          <div className="text-[11px] font-bold uppercase tracking-wider text-[#9dd660] flex items-center gap-1.5">
            {report.gemini_used && <Sparkles className="w-3.5 h-3.5 text-[#26c2a3]" />}
            <span>{report.coach_source}</span>
            <span>•</span>
            <span>
              {report.game_count} {t(lang, 'movesCount') === 'hamle' ? 'maç' : 'games'}
            </span>
            {report.filter_time_class !== 'all' && (
              <>
                <span>•</span>
                <span className="capitalize">{report.filter_time_class}</span>
              </>
            )}
          </div>
          <h1 className="text-xl sm:text-2xl font-extrabold text-white">
            {report.coach.headline[lang]}
          </h1>
          <p className="text-xs sm:text-sm text-[#cfcbb8] max-w-3xl leading-relaxed pt-1">
            {report.coach.executive_summary[lang]}
          </p>
        </div>

        <div className="flex flex-col items-end gap-2 shrink-0">
          <button
            onClick={onDownloadPdf}
            disabled={downloadingPdf}
            className="px-4 py-2.5 rounded-xl bg-[#26c2a3] hover:bg-[#32d6b5] disabled:opacity-60 text-[#0e211e] text-xs font-extrabold flex items-center gap-2 transition shadow-lg"
          >
            {downloadingPdf ? (
              <Loader2 className="w-4 h-4 animate-spin" />
            ) : (
              <FileDown className="w-4 h-4" />
            )}
            {downloadingPdf ? t(lang, 'pdfGenerating') : t(lang, 'batchDownloadPdf')}
          </button>
          {pdfError && (
            <span className="text-[11px] text-[#ff9d92]">{pdfError}</span>
          )}
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
        <div className="bg-[#2b2925] border border-[#3a3731] rounded-xl p-3 text-center">
          <div className="text-2xl font-extrabold font-mono text-[#9ee05e]">
            {report.avg_accuracy.toFixed(1)}%
          </div>
          <div className="text-[10px] uppercase text-[#9c988f] font-semibold mt-0.5">
            {t(lang, 'accuracy')}
          </div>
        </div>
        <div className="bg-[#2b2925] border border-[#3a3731] rounded-xl p-3 text-center">
          <div
            className={`text-2xl font-extrabold font-mono flex items-center justify-center gap-1 ${
              report.accuracy_delta >= 0 ? 'text-[#81b64c]' : 'text-[#fa412d]'
            }`}
          >
            {report.accuracy_delta >= 0 ? (
              <TrendingUp className="w-4 h-4" />
            ) : (
              <TrendingDown className="w-4 h-4" />
            )}
            {report.accuracy_delta > 0 ? '+' : ''}
            {report.accuracy_delta.toFixed(1)}%
          </div>
          <div className="text-[10px] uppercase text-[#9c988f] font-semibold mt-0.5">
            Trend
          </div>
        </div>
        <div className="bg-[#2b2925] border border-[#3a3731] rounded-xl p-3 text-center">
          <div className="text-xl font-extrabold font-mono text-white">
            {report.wins}/{report.draws}/{report.losses}
          </div>
          <div className="text-[10px] uppercase text-[#9c988f] font-semibold mt-1">
            {report.win_rate.toFixed(0)}% {isTr ? 'Puan' : 'Score'}
          </div>
        </div>
        <div className="bg-[#2b2925] border border-[#3a3731] rounded-xl p-3 text-center">
          <div className="text-2xl font-extrabold font-mono text-white">
            ~{report.avg_estimated_elo}
          </div>
          <div className="text-[10px] uppercase text-[#9c988f] font-semibold mt-0.5">
            {t(lang, 'gameRating')}
          </div>
        </div>
        <div className="bg-[#2b2925] border border-[#3a3731] rounded-xl p-3 text-center">
          <div className="text-2xl font-extrabold font-mono text-[#fa412d]">
            {report.total_blunders}
          </div>
          <div className="text-[10px] uppercase text-[#9c988f] font-semibold mt-0.5">
            {CLASSIFICATION_STYLES.blunder.label[lang]}
          </div>
        </div>
        <div className="bg-[#2b2925] border border-[#3a3731] rounded-xl p-3 text-center">
          <div className="text-2xl font-extrabold font-mono text-[#ee6a50]">
            {report.total_missed_mates}
          </div>
          <div className="text-[10px] uppercase text-[#9c988f] font-semibold mt-0.5">
            {t(lang, 'missedMatesTitle')}
          </div>
        </div>
      </div>

      {/* Missed Mate Breakdown Banner */}
      {report.total_missed_mates > 0 && (
        <div className="bg-[#382321] border border-[#fa412d]/45 rounded-xl px-4 py-2.5 flex flex-wrap items-center gap-2 text-xs text-[#ffd5cf]">
          <AlertTriangle className="w-4 h-4 text-[#fa412d] shrink-0" />
          <strong>
            {isTr
              ? `${report.total_missed_mates} kaçırılan zorunlu mat:`
              : `${report.total_missed_mates} missed forced mate(s):`}
          </strong>
          {Object.entries(report.missed_mate_breakdown).map(([k, v]) => (
            <span
              key={k}
              className="font-mono bg-[#ca3431] text-white px-2 py-0.5 rounded font-bold text-[11px]"
            >
              {k}: {v}
            </span>
          ))}
        </div>
      )}

      {/* Accuracy Trend Chart */}
      <div className="bg-[#2b2925] border border-[#3a3731] rounded-2xl p-4 space-y-2">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <h2 className="text-xs font-bold uppercase tracking-wider text-[#b9b5ac]">
            {t(lang, 'batchTrendTitle')}
          </h2>
          <div className="text-[11px] text-[#9c988f] flex items-center gap-3">
            <span className="flex items-center gap-1">
              <span className="w-2.5 h-2.5 rounded-full bg-[#81b64c]" />
              {t(lang, 'win')}
            </span>
            <span className="flex items-center gap-1">
              <span className="w-2.5 h-2.5 rounded-full bg-[#9b968c]" />
              {t(lang, 'draw')}
            </span>
            <span className="flex items-center gap-1">
              <span className="w-2.5 h-2.5 rounded-full bg-[#fa412d]" />
              {t(lang, 'loss')}
            </span>
          </div>
        </div>
        <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-auto block">
          {[25, 50, 75, 100].map((v) => (
            <g key={v}>
              <line
                x1={padL}
                x2={W - padR}
                y1={yFor(v)}
                y2={yFor(v)}
                stroke="#3a3731"
                strokeDasharray="3 3"
              />
              <text
                x={padL - 8}
                y={yFor(v) + 3}
                textAnchor="end"
                fontSize={10}
                fill="#8e8a81"
                fontFamily="monospace"
              >
                {v}%
              </text>
            </g>
          ))}
          <line
            x1={padL}
            x2={W - padR}
            y1={yFor(report.avg_accuracy)}
            y2={yFor(report.avg_accuracy)}
            stroke="#26c2a3"
            strokeDasharray="5 3"
            strokeWidth={1.3}
          />
          {areaD && <path d={areaD} fill="#81b64c" opacity={0.14} />}
          {lineD && <path d={lineD} fill="none" stroke="#81b64c" strokeWidth={2.2} />}
          {pts.map((g, i) => {
            const col =
              g.outcome === 'win' ? '#81b64c' : g.outcome === 'loss' ? '#fa412d' : '#9b968c';
            return (
              <g
                key={g.game_id + i}
                className="cursor-pointer"
                onClick={() => onOpenGame(g.game_id)}
              >
                <title>
                  #{g.index} vs {g.opponent} ({g.outcome}) — {g.accuracy.toFixed(1)}%
                </title>
                <circle
                  cx={xFor(i)}
                  cy={yFor(g.accuracy)}
                  r={pts.length <= 14 ? 5.2 : 4}
                  fill={col}
                  stroke="#1b1a17"
                  strokeWidth={1.5}
                />
                {(pts.length <= 12 || i === 0 || i === pts.length - 1 || i % Math.max(1, Math.floor(pts.length / 7)) === 0) && (
                  <text
                    x={xFor(i)}
                    y={H - 7}
                    textAnchor="middle"
                    fontSize={9.5}
                    fill="#9c988f"
                    fontFamily="monospace"
                  >
                    #{g.index}
                  </text>
                )}
              </g>
            );
          })}
        </svg>
      </div>

      {/* Strengths & Habits */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="bg-[#232b1e] border border-[#81b64c]/35 rounded-2xl p-4 space-y-2">
          <h3 className="text-xs font-bold uppercase tracking-wider text-[#9ee05e] flex items-center gap-1.5">
            <CheckCircle2 className="w-4 h-4" />
            {t(lang, 'batchStrengths')}
          </h3>
          <ul className="space-y-1.5 text-xs text-[#e5e9df] list-disc pl-4">
            {report.coach.strengths[lang].map((s, i) => (
              <li key={i}>{s}</li>
            ))}
          </ul>
        </div>
        <div className="bg-[#332220] border border-[#fa412d]/35 rounded-2xl p-4 space-y-2">
          <h3 className="text-xs font-bold uppercase tracking-wider text-[#ff9d92] flex items-center gap-1.5">
            <AlertTriangle className="w-4 h-4" />
            {t(lang, 'batchHabits')}
          </h3>
          <ul className="space-y-1.5 text-xs text-[#f2dedb] list-disc pl-4">
            {report.coach.habits_to_fix[lang].map((h, i) => (
              <li key={i}>{h}</li>
            ))}
          </ul>
        </div>
      </div>

      {/* Phase & Color & Tactics */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {/* Phases */}
        <div className="bg-[#2b2925] border border-[#3a3731] rounded-2xl p-4 space-y-2.5">
          <h3 className="text-xs font-bold uppercase tracking-wider text-[#b9b5ac]">
            {t(lang, 'batchPhaseTitle')}
          </h3>
          <div className="space-y-2">
            {report.by_phase.map((p) => (
              <div key={p.phase} className="space-y-1">
                <div className="flex justify-between text-xs">
                  <span className="font-semibold text-white">
                    {PHASE_LABELS[lang][p.phase]}
                  </span>
                  <span className="font-mono text-[#c9c5bc]">
                    {p.total_moves > 0 ? `${p.avg_accuracy.toFixed(1)}%` : '—'}{' '}
                    <span className="text-[#8e8a81] text-[10px]">({p.total_moves})</span>
                  </span>
                </div>
                <div className="h-2 bg-[#1c1b18] rounded-full overflow-hidden">
                  <div
                    className="h-full bg-[#81b64c] rounded-full"
                    style={{ width: `${p.total_moves > 0 ? p.avg_accuracy : 0}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Color */}
        <div className="bg-[#2b2925] border border-[#3a3731] rounded-2xl p-4 space-y-2.5">
          <h3 className="text-xs font-bold uppercase tracking-wider text-[#b9b5ac]">
            {t(lang, 'batchColorTitle')}
          </h3>
          <div className="space-y-2">
            {report.by_color.map((b) => (
              <div
                key={b.key}
                className="flex items-center justify-between p-2.5 rounded-xl bg-[#21201d] border border-[#36342f]"
              >
                <div className="flex items-center gap-2">
                  <span
                    className={`w-3.5 h-3.5 rounded-sm border ${
                      b.key === 'white'
                        ? 'bg-[#f0ede6] border-[#c2bfb6]'
                        : 'bg-[#181715] border-[#524f47]'
                    }`}
                  />
                  <div>
                    <div className="text-xs font-bold text-white capitalize">
                      {b.key === 'white' ? t(lang, 'white') : t(lang, 'black')}
                    </div>
                    <div className="text-[10px] text-[#9c988f] font-mono">
                      {b.wins}/{b.draws}/{b.losses} ({b.win_rate.toFixed(0)}%)
                    </div>
                  </div>
                </div>
                <div className="text-right">
                  <div className="text-sm font-extrabold font-mono text-[#9ee05e]">
                    {b.avg_accuracy.toFixed(1)}%
                  </div>
                  <div className="text-[10px] text-[#ff9d92] font-mono">
                    {b.avg_blunders.toFixed(1)} ??
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Tactics Profile */}
        <div className="bg-[#2b2925] border border-[#3a3731] rounded-2xl p-4 space-y-2.5">
          <h3 className="text-xs font-bold uppercase tracking-wider text-[#b9b5ac]">
            {t(lang, 'batchTacticsTitle')}
          </h3>
          {report.tactic_profile.length === 0 ? (
            <div className="text-xs text-[#9c988f]">—</div>
          ) : (
            <div className="space-y-2">
              {report.tactic_profile.slice(0, 6).map((tp) => (
                <div key={tp.tag} className="space-y-0.5">
                  <div className="flex justify-between text-[11px]">
                    <span className="text-[#dedbd4] truncate">
                      {TACTIC_LABELS[lang][tp.tag] || tp.tag}
                    </span>
                    <span className="font-mono font-bold text-[#ff9d92]">{tp.count}</span>
                  </div>
                  <div className="h-1.5 bg-[#1c1b18] rounded-full overflow-hidden">
                    <div
                      className="h-full bg-gradient-to-r from-[#e58f2a] to-[#fa412d] rounded-full"
                      style={{ width: `${Math.max(8, (tp.count / maxTactic) * 100)}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Opening Scorecard */}
      {report.all_openings.length > 0 && (
        <div className="bg-[#2b2925] border border-[#3a3731] rounded-2xl p-4 space-y-2.5 overflow-x-auto">
          <h3 className="text-xs font-bold uppercase tracking-wider text-[#b9b5ac]">
            {t(lang, 'batchOpeningsTitle')}
          </h3>
          <table className="w-full text-xs text-left min-w-[520px]">
            <thead>
              <tr className="text-[10px] uppercase text-[#9c988f] border-b border-[#3a3731]">
                <th className="py-1.5 pr-3">{t(lang, 'opening')}</th>
                <th className="py-1.5 text-center">#</th>
                <th className="py-1.5 text-center">W/D/L</th>
                <th className="py-1.5 text-center">{isTr ? 'Puan%' : 'Score%'}</th>
                <th className="py-1.5 text-center">{t(lang, 'accuracy')}</th>
                <th className="py-1.5 text-right">??/Maç</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#34322d]">
              {report.all_openings.slice(0, 10).map((o) => (
                <tr key={o.name} className="hover:bg-[#32302b]">
                  <td className="py-2 pr-3 font-medium text-white">
                    {o.eco && (
                      <span className="text-[#c9a676] font-mono mr-1.5">{o.eco}</span>
                    )}
                    {o.name}
                  </td>
                  <td className="py-2 text-center font-mono text-[#c9c5bc]">{o.games}</td>
                  <td className="py-2 text-center font-mono text-[#c9c5bc]">
                    {o.wins}/{o.draws}/{o.losses}
                  </td>
                  <td className="py-2 text-center font-mono font-bold text-white">
                    {o.win_rate.toFixed(0)}%
                  </td>
                  <td className="py-2 text-center font-mono font-bold text-[#9ee05e]">
                    {o.avg_accuracy.toFixed(1)}%
                  </td>
                  <td className="py-2 text-right font-mono text-[#ff9d92]">
                    {o.avg_blunders.toFixed(1)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* 4-Week Study Plan */}
      <div className="bg-[#2b2925] border border-[#3a3731] rounded-2xl p-4 space-y-2.5">
        <h3 className="text-xs font-bold uppercase tracking-wider text-[#26c2a3]">
          {t(lang, 'batchStudyPlan')}
        </h3>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
          {report.coach.study_plan[lang].map((step, i) => (
            <div
              key={i}
              className="flex items-start gap-3 p-3 rounded-xl bg-[#21201d] border border-[#36342f]"
            >
              <span className="w-6 h-6 rounded-full bg-[#81b64c] text-[#141411] font-extrabold text-xs flex items-center justify-center shrink-0">
                {i + 1}
              </span>
              <p className="text-xs text-[#e8e6e1] leading-relaxed">{step}</p>
            </div>
          ))}
        </div>
      </div>

      {/* Key Moments */}
      {report.key_moments.length > 0 && (
        <div className="bg-[#2b2925] border border-[#3a3731] rounded-2xl p-4 space-y-2.5">
          <h3 className="text-xs font-bold uppercase tracking-wider text-[#b9b5ac]">
            {t(lang, 'batchKeyMoments')} ({report.key_moments.length})
          </h3>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
            {report.key_moments.map((m) => {
              const st = CLASSIFICATION_STYLES[m.classification];
              return (
                <button
                  key={`${m.game_id}-${m.ply}`}
                  onClick={() => onOpenGame(m.game_id, m.ply)}
                  className="text-left p-3 rounded-xl bg-[#21201d] hover:bg-[#2d2b26] border border-[#36342f] hover:border-[#81b64c]/60 transition space-y-1.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2 min-w-0">
                      <span
                        className="w-6 h-6 rounded-full text-white font-extrabold text-[10px] flex items-center justify-center shrink-0"
                        style={{ backgroundColor: st.bg }}
                      >
                        {st.symbol}
                      </span>
                      <span className="font-mono font-bold text-xs text-white truncate">
                        {m.move_number}
                        {m.side === 'black' ? '...' : '.'} {m.san}
                      </span>
                      {m.missed_mate_in && (
                        <span className="text-[9px] font-bold px-1.5 py-0.5 rounded bg-[#ca3431] text-white">
                          M#{m.missed_mate_in}
                        </span>
                      )}
                    </div>
                    <ArrowUpRight className="w-3.5 h-3.5 text-[#81b64c] shrink-0" />
                  </div>
                  <div className="text-[10px] text-[#9c988f] font-mono">
                    vs {m.opponent} ({m.date}) •{' '}
                    {formatEval(m.eval_before_cp, m.mate_before)} →{' '}
                    {formatEval(m.eval_after_cp, m.mate_after)}
                  </div>
                  <div className="text-[11px] text-[#dcd9d1] line-clamp-2">
                    {m.explanation[lang]}
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* Included Games List */}
      <div className="bg-[#2b2925] border border-[#3a3731] rounded-2xl p-4 space-y-2">
        <h3 className="text-xs font-bold uppercase tracking-wider text-[#b9b5ac]">
          {t(lang, 'batchIncludedGames')} ({pts.length})
        </h3>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
          {[...pts].reverse().map((g) => (
            <button
              key={g.game_id}
              onClick={() => onOpenGame(g.game_id)}
              className="flex items-center justify-between gap-2 p-2.5 rounded-lg bg-[#21201d] hover:bg-[#312f2a] border border-[#35332e] text-left transition"
            >
              <div className="min-w-0">
                <div className="text-xs font-semibold text-white truncate">
                  #{g.index} vs {g.opponent}
                </div>
                <div className="text-[10px] text-[#9c988f] font-mono truncate">
                  {g.date} • {g.time_class} • {g.outcome.toUpperCase()}
                </div>
              </div>
              <div className="text-right shrink-0">
                <div className="text-xs font-extrabold font-mono text-[#9ee05e]">
                  {g.accuracy.toFixed(1)}%
                </div>
                <div className="text-[10px] text-[#ff9d92] font-mono">
                  {g.blunders}??
                </div>
              </div>
            </button>
          ))}
        </div>
      </div>
    </div>
  );
};
