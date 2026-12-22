import React from 'react';
import {
  SkipBack,
  ChevronLeft,
  ChevronRight,
  SkipForward,
  Play,
  Pause,
  RotateCw,
  Volume2,
  VolumeX,
  Flag,
} from 'lucide-react';
import { Lang } from '../types';
import { t } from '../i18n';

interface ReviewControlsProps {
  lang: Lang;
  currentPly: number;
  totalPlies: number;
  isPlaying: boolean;
  autoPauseKey: boolean;
  soundEnabled: boolean;
  speedMs: number;
  onFirst: () => void;
  onPrev: () => void;
  onNext: () => void;
  onLast: () => void;
  onTogglePlay: () => void;
  onFlip: () => void;
  onToggleAutoPause: () => void;
  onToggleSound: () => void;
  onSpeedChange: (ms: number) => void;
  onPrevKey: () => void;
  onNextKey: () => void;
}

export const ReviewControls: React.FC<ReviewControlsProps> = ({
  lang,
  currentPly,
  totalPlies,
  isPlaying,
  autoPauseKey,
  soundEnabled,
  speedMs,
  onFirst,
  onPrev,
  onNext,
  onLast,
  onTogglePlay,
  onFlip,
  onToggleAutoPause,
  onToggleSound,
  onSpeedChange,
  onPrevKey,
  onNextKey,
}) => {
  return (
    <div className="bg-[#2b2925] border border-[#3a3731] rounded-xl p-2.5 space-y-2">
      <div className="flex items-center justify-between gap-1.5">
        <button
          onClick={onFirst}
          disabled={currentPly <= 0}
          className="flex-1 h-9 rounded-lg bg-[#35332d] hover:bg-[#413e37] disabled:opacity-35 flex items-center justify-center transition"
          title="First (Home)"
        >
          <SkipBack className="w-4 h-4" />
        </button>
        <button
          onClick={onPrev}
          disabled={currentPly <= 0}
          className="flex-1 h-9 rounded-lg bg-[#35332d] hover:bg-[#413e37] disabled:opacity-35 flex items-center justify-center transition"
          title="Prev (←)"
        >
          <ChevronLeft className="w-5 h-5" />
        </button>
        <button
          onClick={onTogglePlay}
          className="flex-[1.5] h-9 rounded-lg bg-[#81b64c] hover:bg-[#91c45c] text-[#141411] font-bold flex items-center justify-center gap-1.5 text-xs transition shadow"
          title="Play / Pause (Space)"
        >
          {isPlaying ? (
            <Pause className="w-4 h-4 fill-current" />
          ) : (
            <Play className="w-4 h-4 fill-current" />
          )}
          <span className="hidden sm:inline">
            {isPlaying ? t(lang, 'pause') : t(lang, 'watchReview')}
          </span>
        </button>
        <button
          onClick={onNext}
          disabled={currentPly >= totalPlies}
          className="flex-1 h-9 rounded-lg bg-[#35332d] hover:bg-[#413e37] disabled:opacity-35 flex items-center justify-center transition"
          title="Next (→)"
        >
          <ChevronRight className="w-5 h-5" />
        </button>
        <button
          onClick={onLast}
          disabled={currentPly >= totalPlies}
          className="flex-1 h-9 rounded-lg bg-[#35332d] hover:bg-[#413e37] disabled:opacity-35 flex items-center justify-center transition"
          title="Last (End)"
        >
          <SkipForward className="w-4 h-4" />
        </button>
      </div>

      {/* Secondary row */}
      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] pt-0.5">
        <div className="flex items-center gap-1.5">
          <button
            onClick={onPrevKey}
            className="px-2 py-1 rounded bg-[#35332d] hover:bg-[#413e37] text-[#dcd9d1] flex items-center gap-1 transition"
          >
            <Flag className="w-3 h-3 text-[#fa412d]" />
            <span>{t(lang, 'prevKey')}</span>
          </button>
          <button
            onClick={onNextKey}
            className="px-2 py-1 rounded bg-[#35332d] hover:bg-[#413e37] text-[#dcd9d1] flex items-center gap-1 transition"
          >
            <span>{t(lang, 'nextKey')}</span>
            <Flag className="w-3 h-3 text-[#26c2a3]" />
          </button>
        </div>

        <div className="flex items-center gap-1.5">
          <label className="flex items-center gap-1.5 text-[#b7b3aa] cursor-pointer select-none">
            <input
              type="checkbox"
              checked={autoPauseKey}
              onChange={onToggleAutoPause}
              className="accent-[#81b64c] rounded"
            />
            <span>{t(lang, 'autoPauseKey')}</span>
          </label>
        </div>
      </div>

      <div className="flex items-center justify-between gap-2 text-[11px] border-t border-[#34322d] pt-2">
        <div className="flex items-center gap-1.5">
          <button
            onClick={onFlip}
            className="px-2 py-1 rounded bg-[#21201d] hover:bg-[#35332d] text-[#c7c3ba] flex items-center gap-1 transition"
          >
            <RotateCw className="w-3 h-3" />
            {t(lang, 'flipBoard')}
          </button>
          <button
            onClick={onToggleSound}
            className="px-2 py-1 rounded bg-[#21201d] hover:bg-[#35332d] text-[#c7c3ba] flex items-center gap-1 transition"
          >
            {soundEnabled ? (
              <Volume2 className="w-3 h-3 text-[#81b64c]" />
            ) : (
              <VolumeX className="w-3 h-3 text-[#807c74]" />
            )}
            {soundEnabled ? t(lang, 'soundOn') : t(lang, 'soundOff')}
          </button>
        </div>

        <div className="flex items-center gap-1">
          <span className="text-[#8e8a81]">{t(lang, 'speed')}:</span>
          {[
            { label: '0.5x', ms: 1900 },
            { label: '1x', ms: 1150 },
            { label: '2x', ms: 620 },
          ].map((opt) => (
            <button
              key={opt.ms}
              onClick={() => onSpeedChange(opt.ms)}
              className={`px-1.5 py-0.5 rounded font-mono text-[10px] transition ${
                speedMs === opt.ms
                  ? 'bg-[#81b64c] text-[#141411] font-bold'
                  : 'bg-[#21201d] text-[#a6a299] hover:text-white'
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
};
