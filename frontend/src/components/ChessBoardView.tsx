import React, { useMemo } from 'react';
import { Chessboard } from 'react-chessboard';
import { Arrow, Square } from 'react-chessboard/dist/chessboard/types';
import { MoveAnalysis, Side } from '../types';
import { CLASSIFICATION_STYLES } from '../i18n';

interface ChessBoardViewProps {
  fen: string;
  orientation: Side;
  currentMove: MoveAnalysis | null;
  previewMoveUci?: string | null;
  showBadge: boolean;
  showBestArrow: boolean;
}

function squareToPercent(sq: string, orientation: Side): { left: number; top: number } {
  const file = sq.charCodeAt(0) - 97; // 0..7 (a..h)
  const rank = parseInt(sq[1], 10) - 1; // 0..7 (1..8)
  const col = orientation === 'white' ? file : 7 - file;
  const row = orientation === 'white' ? 7 - rank : rank;
  // Position at the top-right corner of the square
  return {
    left: ((col + 1) / 8) * 100,
    top: (row / 8) * 100,
  };
}

function squareCenterPercent(sq: string, orientation: Side): { x: number; y: number } {
  const file = sq.charCodeAt(0) - 97;
  const rank = parseInt(sq[1], 10) - 1;
  const col = orientation === 'white' ? file : 7 - file;
  const row = orientation === 'white' ? 7 - rank : rank;
  return {
    x: ((col + 0.5) / 8) * 100,
    y: ((row + 0.5) / 8) * 100,
  };
}

export const ChessBoardView: React.FC<ChessBoardViewProps> = ({
  fen,
  orientation,
  currentMove,
  previewMoveUci,
  showBadge,
  showBestArrow,
}) => {
  const { customSquareStyles, customArrows } = useMemo(() => {
    const styles: Record<string, React.CSSProperties> = {};
    const arrows: Arrow[] = [];

    if (previewMoveUci && previewMoveUci.length >= 4) {
      const from = previewMoveUci.slice(0, 2) as Square;
      const to = previewMoveUci.slice(2, 4) as Square;
      styles[from] = { backgroundColor: 'rgba(129, 182, 76, 0.35)' };
      styles[to] = { backgroundColor: 'rgba(129, 182, 76, 0.55)' };
      arrows.push([from, to, 'rgba(129, 182, 76, 0.9)']);
      return { customSquareStyles: styles, customArrows: arrows };
    }

    if (currentMove) {
      const clsStyle = CLASSIFICATION_STYLES[currentMove.classification];
      styles[currentMove.from_square] = {
        backgroundColor: clsStyle.squareHighlight,
      };
      styles[currentMove.to_square] = {
        backgroundColor: clsStyle.squareHighlight,
        boxShadow:
          currentMove.classification === 'blunder'
            ? 'inset 0 0 0 3px rgba(250, 65, 45, 0.95)'
            : currentMove.classification === 'brilliant'
            ? 'inset 0 0 0 3px rgba(38, 194, 163, 0.95)'
            : undefined,
      };

      const isError =
        currentMove.classification === 'inaccuracy' ||
        currentMove.classification === 'mistake' ||
        currentMove.classification === 'miss' ||
        currentMove.classification === 'blunder';

      // Draw played move arrow on errors so player immediately sees what went wrong
      if (isError) {
        arrows.push([
          currentMove.from_square as Square,
          currentMove.to_square as Square,
          `${clsStyle.arrowColor}cc`,
        ]);
      }

      // Draw best engine move arrow (green) when different from played move
      if (
        showBestArrow &&
        currentMove.best_move_from &&
        currentMove.best_move_to &&
        currentMove.best_move_uci !== currentMove.uci &&
        (isError || currentMove.classification === 'good')
      ) {
        styles[currentMove.best_move_to] = {
          ...(styles[currentMove.best_move_to] || {}),
          boxShadow: 'inset 0 0 0 3px rgba(129, 182, 76, 0.8)',
        };
        arrows.push([
          currentMove.best_move_from as Square,
          currentMove.best_move_to as Square,
          'rgba(129, 182, 76, 0.92)',
        ]);
      }
    }

    return { customSquareStyles: styles, customArrows: arrows };
  }, [currentMove, previewMoveUci, showBestArrow]);

  const badgePos =
    showBadge && !previewMoveUci && currentMove
      ? squareToPercent(currentMove.to_square, orientation)
      : null;

  const clsStyle = currentMove
    ? CLASSIFICATION_STYLES[currentMove.classification]
    : null;

  const oppReplyArrow = useMemo(() => {
    if (previewMoveUci || !currentMove) return null;
    if (currentMove.classification !== 'mistake' && currentMove.classification !== 'blunder') {
      return null;
    }
    const uci = currentMove.pv_after_uci?.[0];
    if (!uci || uci.length < 4) return null;
    const fromSq = uci.slice(0, 2);
    const toSq = uci.slice(2, 4);
    if (fromSq === toSq) return null;
    const p1 = squareCenterPercent(fromSq, orientation);
    const p2 = squareCenterPercent(toSq, orientation);
    const dx = p2.x - p1.x;
    const dy = p2.y - p1.y;
    const dist = Math.hypot(dx, dy);
    if (dist < 0.5) return null;
    const ux = dx / dist;
    const uy = dy / dist;
    return {
      x1: p1.x + ux * 2.5,
      y1: p1.y + uy * 2.5,
      x2: p2.x - ux * 2.8,
      y2: p2.y - uy * 2.8,
    };
  }, [currentMove, orientation, previewMoveUci]);

  return (
    <div className="relative w-full aspect-square rounded-md overflow-hidden shadow-2xl shadow-black/50 border border-[#3a3731]">
      <Chessboard
        id="game-review-board"
        position={fen}
        boardOrientation={orientation}
        arePiecesDraggable={false}
        animationDuration={220}
        customDarkSquareStyle={{ backgroundColor: '#769656' }}
        customLightSquareStyle={{ backgroundColor: '#eeeed2' }}
        customSquareStyles={customSquareStyles}
        customArrows={customArrows}
        customArrowColor="#81b64c"
      />

      {oppReplyArrow && (
        <svg
          viewBox="0 0 100 100"
          className="pointer-events-none absolute inset-0 w-full h-full z-10"
        >
          <defs>
            <marker
              id="live-opp-reply"
              markerWidth="4.2"
              markerHeight="4.2"
              refX="2.5"
              refY="2.1"
              orient="auto"
            >
              <path d="M0,0 L4.2,2.1 L0,4.2 Z" fill="#9b3596" />
            </marker>
          </defs>
          <line
            x1={oppReplyArrow.x1}
            y1={oppReplyArrow.y1}
            x2={oppReplyArrow.x2}
            y2={oppReplyArrow.y2}
            stroke="#9b3596"
            strokeWidth="1.25"
            strokeLinecap="round"
            strokeDasharray="2.3 1.7"
            opacity="0.92"
            markerEnd="url(#live-opp-reply)"
          />
        </svg>
      )}

      {badgePos && clsStyle && currentMove && (
        <div
          key={`badge-${currentMove.ply}`}
          className={`pointer-events-none absolute z-20 -translate-x-2/3 -translate-y-1/3 w-7 h-7 sm:w-8 sm:h-8 rounded-full flex items-center justify-center text-white font-extrabold text-xs sm:text-sm border-2 border-white shadow-lg badge-pop ${
            currentMove.classification === 'blunder' ? 'key-moment-pulse' : ''
          }`}
          style={{
            left: `${badgePos.left}%`,
            top: `${badgePos.top}%`,
            backgroundColor: clsStyle.bg,
          }}
        >
          {clsStyle.symbol}
        </div>
      )}
    </div>
  );
};
