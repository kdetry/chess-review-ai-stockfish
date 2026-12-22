import { Classification } from '../types';

let audioCtx: AudioContext | null = null;

function getCtx(): AudioContext | null {
  if (typeof window === 'undefined') return null;
  if (!audioCtx) {
    const Ctx =
      window.AudioContext ||
      (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    if (!Ctx) return null;
    audioCtx = new Ctx();
  }
  if (audioCtx.state === 'suspended') {
    audioCtx.resume().catch(() => {});
  }
  return audioCtx;
}

function tone(
  freq: number,
  duration: number,
  type: OscillatorType = 'sine',
  gainValue = 0.08,
  delay = 0
) {
  const ctx = getCtx();
  if (!ctx) return;
  const now = ctx.currentTime + delay;
  const osc = ctx.createOscillator();
  const gain = ctx.createGain();
  osc.type = type;
  osc.frequency.setValueAtTime(freq, now);
  gain.gain.setValueAtTime(0.0001, now);
  gain.gain.exponentialRampToValueAtTime(gainValue, now + 0.01);
  gain.gain.exponentialRampToValueAtTime(0.0001, now + duration);
  osc.connect(gain);
  gain.connect(ctx.destination);
  osc.start(now);
  osc.stop(now + duration + 0.02);
}

export function playMoveSound(opts: {
  captured?: boolean;
  isCheck?: boolean;
  classification?: Classification;
}) {
  if (opts.classification === 'brilliant') {
    tone(523.25, 0.14, 'triangle', 0.09, 0);
    tone(659.25, 0.16, 'triangle', 0.09, 0.08);
    tone(783.99, 0.28, 'triangle', 0.1, 0.16);
    return;
  }
  if (opts.classification === 'blunder') {
    tone(220, 0.18, 'sawtooth', 0.055, 0);
    tone(165, 0.26, 'sawtooth', 0.06, 0.12);
    return;
  }
  if (opts.classification === 'mistake' || opts.classification === 'miss') {
    tone(280, 0.14, 'triangle', 0.06, 0);
    tone(220, 0.18, 'triangle', 0.055, 0.09);
    return;
  }
  if (opts.isCheck) {
    tone(480, 0.09, 'triangle', 0.07, 0);
    tone(640, 0.11, 'triangle', 0.06, 0.05);
    return;
  }
  if (opts.captured) {
    tone(170, 0.08, 'square', 0.06, 0);
    tone(110, 0.09, 'triangle', 0.08, 0.02);
    return;
  }
  // Crisp wood-like click
  tone(260, 0.055, 'triangle', 0.07, 0);
}
