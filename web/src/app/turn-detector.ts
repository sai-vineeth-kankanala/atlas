/**
 * Decides when you start and stop talking, from the loudness of the microphone (voice activity detection).
 * It learns your room's background noise, so it works in quiet and noisy places.
 */
export type TurnEvent = 'speech-start' | 'speech-end' | 'discard' | null;

export interface TurnDetectorOptions {
  startMs: number;      // loud this long = you started talking
  endSilenceMs: number; // quiet this long = you finished your turn
  minSpeechMs: number;  // shorter sounds (a cough, a click) are ignored
  maxTurnMs: number;    // a turn never runs longer than this, so constant noise can't record forever
  minLevel: number;     // never treat sound quieter than this as speech
  ratio: number;        // speech must be this many times louder than the background noise
}

export const DEFAULT_TURN_OPTIONS: TurnDetectorOptions = {
  startMs: 120,
  endSilenceMs: 800,
  minSpeechMs: 300,
  maxTurnMs: 30_000,
  minLevel: 0.012,
  ratio: 3,
};

export class TurnDetector {
  /** Raise while Atlas is speaking, so its own voice from the speakers is not mistaken for yours. */
  boost = 1;
  private noise = 0.004;
  private speaking = false;
  private loudMs = 0;
  private quietMs = 0;
  private speechMs = 0;
  private quietest = Infinity; // quietest moment of the current turn

  constructor(private readonly opts: TurnDetectorOptions = DEFAULT_TURN_OPTIONS) {}

  get threshold(): number {
    return Math.max(this.opts.minLevel, this.noise * this.opts.ratio) * this.boost;
  }

  push(level: number, frameMs: number): TurnEvent {
    const loud = level > this.threshold;
    if (!this.speaking) {
      if (loud) {
        this.loudMs += frameMs;
        if (this.loudMs >= this.opts.startMs) {
          this.speaking = true;
          this.speechMs = this.loudMs;
          this.quietMs = 0;
          this.quietest = level;
          return 'speech-start';
        }
      } else {
        this.loudMs = 0;
        // Learn the background noise, but not while Atlas talks: its voice from the speakers isn't "background".
        if (this.boost === 1) this.noise = this.noise * 0.95 + level * 0.05;
      }
      return null;
    }

    this.speechMs += frameMs;
    this.quietest = Math.min(this.quietest, level);
    if (this.speechMs >= this.opts.maxTurnMs) {
      // Speech has pauses; a fan doesn't. If it was never quiet, that sound is the new background noise.
      this.noise = Math.max(this.noise, this.quietest);
      this.reset();
      return 'speech-end';
    }
    if (loud) {
      this.quietMs = 0;
      return null;
    }
    this.quietMs += frameMs;
    if (this.quietMs < this.opts.endSilenceMs) return null;
    this.speaking = false;
    this.loudMs = 0;
    return this.speechMs - this.quietMs >= this.opts.minSpeechMs ? 'speech-end' : 'discard';
  }

  reset(): void {
    this.speaking = false;
    this.loudMs = this.quietMs = this.speechMs = 0;
  }
}

/** Loudness of one piece of sound (root mean square). */
export function rms(frame: Float32Array): number {
  let sum = 0;
  for (let i = 0; i < frame.length; i++) sum += frame[i] * frame[i];
  return frame.length ? Math.sqrt(sum / frame.length) : 0;
}

/** Joins sound pieces into a 16 kHz mono WAV file, the format speech recognition works best with. */
export function toWav(chunks: Float32Array[], inputRate: number, outputRate = 16000): Blob {
  const total = chunks.reduce((n, c) => n + c.length, 0);
  const input = new Float32Array(total);
  let offset = 0;
  for (const c of chunks) {
    input.set(c, offset);
    offset += c.length;
  }
  const ratio = inputRate / outputRate;
  const length = Math.floor(total / ratio);
  const view = new DataView(new ArrayBuffer(44 + length * 2));
  const text = (at: number, s: string) => [...s].forEach((ch, i) => view.setUint8(at + i, ch.charCodeAt(0)));
  text(0, 'RIFF');
  view.setUint32(4, 36 + length * 2, true);
  text(8, 'WAVE');
  text(12, 'fmt ');
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true); // PCM
  view.setUint16(22, 1, true); // mono
  view.setUint32(24, outputRate, true);
  view.setUint32(28, outputRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  text(36, 'data');
  view.setUint32(40, length * 2, true);
  for (let i = 0; i < length; i++) {
    const start = Math.floor(i * ratio);
    const end = Math.max(start + 1, Math.floor((i + 1) * ratio));
    let sum = 0;
    for (let j = start; j < end && j < total; j++) sum += input[j];
    const sample = Math.max(-1, Math.min(1, sum / (end - start)));
    view.setInt16(44 + i * 2, sample < 0 ? sample * 0x8000 : sample * 0x7fff, true);
  }
  return new Blob([view.buffer], { type: 'audio/wav' });
}
