import { TurnDetector, rms, toWav } from './turn-detector';

const FRAME_MS = 20;
const feed = (d: TurnDetector, level: number, ms: number) => {
  const events = [];
  for (let t = 0; t < ms; t += FRAME_MS) {
    const e = d.push(level, FRAME_MS);
    if (e) events.push(e);
  }
  return events;
};

describe('TurnDetector', () => {
  it('detects the start and end of a spoken turn', () => {
    const d = new TurnDetector();
    expect(feed(d, 0.002, 1000)).toEqual([]);           // quiet room
    expect(feed(d, 0.1, 1200)).toEqual(['speech-start']); // you talk for 1.2 s
    expect(feed(d, 0.002, 1000)).toEqual(['speech-end']); // then stop
  });

  it('ignores a short click or cough', () => {
    const d = new TurnDetector();
    feed(d, 0.002, 500);
    expect([...feed(d, 0.1, 160), ...feed(d, 0.002, 1000)]).toEqual(['speech-start', 'discard']);
  });

  it('a short pause mid-sentence does not end the turn', () => {
    const d = new TurnDetector();
    feed(d, 0.002, 500);
    expect([...feed(d, 0.1, 600), ...feed(d, 0.002, 400), ...feed(d, 0.1, 600)]).toEqual(['speech-start']);
  });

  it('constant noise ends the turn at the limit and becomes the new background', () => {
    const d = new TurnDetector();
    feed(d, 0.002, 500);
    expect(feed(d, 0.03, 40_000)).toEqual(['speech-start', 'speech-end']); // a fan switched on, once only
    expect(feed(d, 0.2, 600)).toEqual(['speech-start']);                   // your voice still gets through
  });

  it('needs a louder voice to interrupt while Atlas is speaking', () => {
    const d = new TurnDetector();
    feed(d, 0.002, 500);
    d.boost = 2.5;
    expect(feed(d, 0.02, 600)).toEqual([]);              // Atlas's own voice leaking from speakers
    expect(feed(d, 0.1, 600)).toEqual(['speech-start']); // you, speaking up
  });
});

describe('audio helpers', () => {
  it('measures loudness', () => {
    expect(rms(new Float32Array([0.5, -0.5, 0.5, -0.5]))).toBeCloseTo(0.5);
  });

  it('makes a 16 kHz mono WAV file', async () => {
    const wav = toWav([new Float32Array(48000)], 48000); // 1 second at 48 kHz
    const header = new DataView(await wav.arrayBuffer());
    expect(wav.type).toBe('audio/wav');
    expect(header.getUint32(24, true)).toBe(16000);
    expect(wav.size).toBe(44 + 16000 * 2);
  });
});
