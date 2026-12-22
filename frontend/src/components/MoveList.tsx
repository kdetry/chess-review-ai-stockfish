import React, { useEffect, useRef } from 'react';
import { MoveAnalysis } from '../types';
import { CLASSIFICATION_STYLES } from '../i18n';

interface MoveListProps {
  moves: MoveAnalysis[];
  currentPly: number;
  onSelectPly: (ply: number) => void;
}

export const MoveList: React.FC<MoveListProps> = ({
  moves,
  currentPly,
  onSelectPly,
}) => {
  const activeRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    activeRef.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }, [currentPly]);

  // Group into pairs by full move
  const pairs: { num: number; white?: MoveAnalysis; black?: MoveAnalysis }[] = [];
  for (const mv of moves) {
    if (mv.side === 'white' || pairs.length === 0) {
      pairs.push({
        num: mv.move_number,
        white: mv.side === 'white' ? mv : undefined,
        black: mv.side === 'black' ? mv : undefined,
      });
    } else {
      pairs[pairs.length - 1].black = mv;
    }
  }

  const renderCell = (mv?: MoveAnalysis) => {
    if (!mv) return <div />;
    const active = mv.ply === currentPly;
    const st = CLASSIFICATION_STYLES[mv.classification];
    const showMiniBadge =
      mv.classification !== 'good' &&
      mv.classification !== 'excellent' &&
      mv.classification !== 'book';

    return (
      <button
        ref={active ? activeRef : undefined}
        onClick={() => onSelectPly(mv.ply)}
        className={`flex items-center justify-between gap-1 px-2 py-1 rounded text-xs font-mono transition ${
          active
            ? 'bg-[#81b64c]/25 text-white ring-1 ring-[#81b64c]'
            : 'hover:bg-[#36342f] text-[#dcd9d1]'
        }`}
      >
        <span className="truncate font-semibold">{mv.san}</span>
        {showMiniBadge && (
          <span
            className="w-4 h-4 rounded-full text-[9px] font-extrabold text-white flex items-center justify-center shrink-0"
            style={{ backgroundColor: st.bg }}
          >
            {st.symbol}
          </span>
        )}
      </button>
    );
  };

  return (
    <div className="bg-[#2b2925] border border-[#3a3731] rounded-xl p-2 max-h-[340px] overflow-y-auto">
      <div className="space-y-0.5">
        {pairs.map((p) => (
          <div
            key={p.num}
            className="grid grid-cols-[28px_1fr_1fr] items-center gap-1"
          >
            <span className="text-[11px] font-mono text-[#7c7870] text-right pr-1">
              {p.num}.
            </span>
            {renderCell(p.white)}
            {renderCell(p.black)}
          </div>
        ))}
      </div>
    </div>
  );
};
