import React from 'react';
import { Side } from '../types';
import { formatEval } from '../i18n';

interface EvalBarProps {
  winPctWhite: number; // 0..100
  evalCp?: number | null;
  mate?: number | null;
  orientation: Side;
}

export const EvalBar: React.FC<EvalBarProps> = ({
  winPctWhite,
  evalCp,
  mate,
  orientation,
}) => {
  const clamped = Math.max(2, Math.min(98, winPctWhite));
  const whiteHeight = `${clamped}%`;
  const label = formatEval(evalCp, mate);
  const whiteWinning =
    (mate !== undefined && mate !== null && mate > 0) ||
    ((mate === undefined || mate === null) && (evalCp ?? 0) >= 0);

  const labelAtBottom =
    (orientation === 'white' && whiteWinning) ||
    (orientation === 'black' && !whiteWinning);

  return (
    <div className="w-7 sm:w-8 shrink-0 rounded-md overflow-hidden bg-[#2b2925] border border-[#3a3731] relative flex flex-col justify-end select-none shadow-inner">
      {orientation === 'white' ? (
        <>
          <div className="w-full bg-[#36342f] flex-1 transition-all duration-300" />
          <div
            className="w-full bg-[#f0ede6] transition-all duration-300 ease-out"
            style={{ height: whiteHeight }}
          />
        </>
      ) : (
        <>
          <div
            className="w-full bg-[#f0ede6] transition-all duration-300 ease-out"
            style={{ height: whiteHeight }}
          />
          <div className="w-full bg-[#36342f] flex-1 transition-all duration-300" />
        </>
      )}

      <span
        className={`absolute left-0 right-0 text-center text-[10px] font-mono font-bold leading-none px-0.5 ${
          labelAtBottom ? 'bottom-1.5' : 'top-1.5'
        } ${whiteWinning ? 'text-[#21201d]' : 'text-[#f0ede6]'}`}
      >
        {label.replace('-', '')}
      </span>
    </div>
  );
};
