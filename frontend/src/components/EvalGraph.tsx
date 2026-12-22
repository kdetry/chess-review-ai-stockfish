import React, { useState } from 'react';
import { Lang, MoveAnalysis } from '../types';
import { CLASSIFICATION_STYLES, formatEval } from '../i18n';

interface EvalGraphProps {
  moves: MoveAnalysis[];
  currentPly: number;
  onSelectPly: (ply: number) => void;
  lang: Lang;
  height?: number;
}

export const EvalGraph: React.FC<EvalGraphProps> = ({
  moves,
  currentPly,
  onSelectPly,
  lang,
  height = 104,
}) => {
  const [hoveredPly, setHoveredPly] = useState<number | null>(null);

  if (!moves.length) return null;

  const width = 560;
  const padX = 4;
  const padY = 6;
  const innerW = width - padX * 2;
  const innerH = height - padY * 2;
  const total = moves.length;

  const xFor = (ply: number) => padX + (ply / total) * innerW;
  const yFor = (winWhite: number) =>
    padY + (1 - Math.max(0, Math.min(100, winWhite)) / 100) * innerH;

  const points: { ply: number; win: number; move?: MoveAnalysis }[] = [
    { ply: 0, win: moves[0]?.win_pct_before_white ?? 50 },
    ...moves.map((m) => ({ ply: m.ply, win: m.win_pct_after_white, move: m })),
  ];

  const linePath = points
    .map((p, i) => `${i === 0 ? 'M' : 'L'} ${xFor(p.ply).toFixed(1)} ${yFor(p.win).toFixed(1)}`)
    .join(' ');

  const areaPath =
    `${linePath} L ${xFor(total).toFixed(1)} ${yFor(0).toFixed(1)} ` +
    `L ${xFor(0).toFixed(1)} ${yFor(0).toFixed(1)} Z`;

  const midY = yFor(50);

  const handleSvgClick = (e: React.MouseEvent<SVGSVGElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const relX = (e.clientX - rect.left) / rect.width;
    const ply = Math.max(0, Math.min(total, Math.round(relX * total)));
    onSelectPly(ply);
  };

  const handleSvgMove = (e: React.MouseEvent<SVGSVGElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const relX = (e.clientX - rect.left) / rect.width;
    const ply = Math.max(0, Math.min(total, Math.round(relX * total)));
    setHoveredPly(ply);
  };

  const activePoint =
    points[Math.max(0, Math.min(points.length - 1, currentPly))];
  const hoveredMove =
    hoveredPly !== null && hoveredPly > 0 ? moves[hoveredPly - 1] : null;

  return (
    <div className="relative rounded-lg overflow-hidden bg-[#2b2925] border border-[#3a3731] select-none">
      <svg
        viewBox={`0 0 ${width} ${height}`}
        className="w-full h-auto block cursor-pointer"
        onClick={handleSvgClick}
        onMouseMove={handleSvgMove}
        onMouseLeave={() => setHoveredPly(null)}
        preserveAspectRatio="none"
      >
        {/* Black advantage background */}
        <rect x={0} y={0} width={width} height={height} fill="#36342f" />
        {/* White advantage area */}
        <path d={areaPath} fill="#edeae2" opacity={0.92} />
        {/* 50% centerline */}
        <line
          x1={0}
          x2={width}
          y1={midY}
          y2={midY}
          stroke="#757169"
          strokeDasharray="3 3"
          strokeWidth={0.8}
        />
        {/* Crisp edge line */}
        <path d={linePath} fill="none" stroke="#9b968c" strokeWidth={1.3} />

        {/* Current ply cursor */}
        {activePoint && (
          <>
            <line
              x1={xFor(activePoint.ply)}
              x2={xFor(activePoint.ply)}
              y1={0}
              y2={height}
              stroke="#81b64c"
              strokeWidth={1.6}
            />
            <circle
              cx={xFor(activePoint.ply)}
              cy={yFor(activePoint.win)}
              r={4}
              fill="#81b64c"
              stroke="#1b1a17"
              strokeWidth={1.5}
            />
          </>
        )}

        {/* Dots for critical moves */}
        {moves.map((m) => {
          if (
            m.classification !== 'blunder' &&
            m.classification !== 'brilliant' &&
            m.classification !== 'miss' &&
            m.classification !== 'great'
          ) {
            return null;
          }
          const st = CLASSIFICATION_STYLES[m.classification];
          return (
            <circle
              key={m.ply}
              cx={xFor(m.ply)}
              cy={yFor(m.win_pct_after_white)}
              r={3.2}
              fill={st.bg}
              stroke="#1b1a17"
              strokeWidth={1}
            />
          );
        })}
      </svg>

      {hoveredMove && (
        <div
          className="pointer-events-none absolute top-1.5 px-2 py-0.5 rounded bg-[#141311]/95 border border-[#45423c] text-[10px] font-mono text-white shadow-lg flex items-center gap-1.5"
          style={{
            left: `${Math.min(78, Math.max(2, (hoveredMove.ply / total) * 100 - 8))}%`,
          }}
        >
          <span
            className="w-2 h-2 rounded-full inline-block"
            style={{
              backgroundColor: CLASSIFICATION_STYLES[hoveredMove.classification].bg,
            }}
          />
          <span>
            {hoveredMove.move_number}.
            {hoveredMove.side === 'black' ? '..' : ''}
            {hoveredMove.san}
          </span>
          <span className="text-[#a9a59c]">
            {formatEval(hoveredMove.eval_after_cp, hoveredMove.mate_after)}
          </span>
          <span
            className="font-sans font-semibold"
            style={{ color: CLASSIFICATION_STYLES[hoveredMove.classification].color }}
          >
            {CLASSIFICATION_STYLES[hoveredMove.classification].label[lang]}
          </span>
        </div>
      )}
    </div>
  );
};
