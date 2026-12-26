import { Injectable, signal } from '@angular/core';
import { TurnDetector, rms, toWav } from './turn-detector';

const PRE_ROLL_MS = 400; // keep the sound just before speech is detected, so the first word isn't cut off

/**
 * Keeps the microphone open for a hands-free conversation and hands over each thing you say as a WAV file.
 * Sound is only kept in memory for the turn being spoken.
 */
@Injectable({ providedIn: 'root' })
export class Conversation {
  readonly level = signal(0); // microphone loudness, for the on-screen meter
  readonly micSilent = signal(false); // true when the microphone sends no sound at all (muted or blocked)

  onSpeechStart: () => void = () => undefined;
  onTurn: (wav: Blob) => void = () => undefined;
  onDiscard: () => void = () => undefined; // it was only a cough or a click

  private context: AudioContext | null = null;
  private stream: MediaStream | null = null;
  private node: AudioWorkletNode | null = null;
  private readonly detector = new TurnDetector();
  private preRoll: Float32Array[] = [];
  private turn: Float32Array[] = [];
  private capturing = false;
  private paused = false;
  private loudest = 0;
  private silenceCheck: ReturnType<typeof setTimeout> | null = null;

  async start(): Promise<void> {
    try {
      await this.open();
    } catch (error) {
      this.stop(); // never leave the microphone half open
      throw error;
    }
  }

  private async open(): Promise<void> {
    // Create the audio engine right away, while the click still counts as "the user did this".
    // Browsers keep audio created later in a paused ("suspended") state, and then no sound arrives.
    this.context = new AudioContext();
    this.stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    });
    await this.context.resume();
    await this.context.audioWorklet.addModule('pcm-recorder.js');
    const track = this.stream.getAudioTracks()[0];
    track.onmute = () => this.micSilent.set(true);
    track.onunmute = () => this.micSilent.set(false);
    this.loudest = 0;
    this.micSilent.set(track.muted);
    // A working microphone always picks up a little room noise. Total silence means it's muted or blocked.
    this.silenceCheck = setTimeout(() => this.micSilent.set(track.muted || this.loudest < 0.0005), 3000);
    const source = this.context.createMediaStreamSource(this.stream);
    this.node = new AudioWorkletNode(this.context, 'pcm-recorder');
    this.node.port.onmessage = (e: MessageEvent<Float32Array>) => this.onFrame(e.data);
    const mute = this.context.createGain();
    mute.gain.value = 0; // the graph must reach the speakers to run, but we never play the mic back
    source.connect(this.node).connect(mute).connect(this.context.destination);
  }

  stop(): void {
    if (this.silenceCheck) clearTimeout(this.silenceCheck);
    this.micSilent.set(false);
    this.node?.disconnect();
    this.stream?.getTracks().forEach((t) => t.stop());
    void this.context?.close();
    this.node = this.stream = this.context = null;
    this.clear();
    this.level.set(0);
  }

  /** Stop listening while Atlas is thinking. */
  pause(paused: boolean): void {
    this.paused = paused;
    this.clear();
  }

  /** While Atlas talks, only a clearly louder voice (yours) interrupts it. */
  setAtlasSpeaking(speaking: boolean): void {
    this.detector.boost = speaking ? 2.5 : 1;
  }

  private clear(): void {
    this.detector.reset();
    this.capturing = false;
    this.preRoll = [];
    this.turn = [];
  }

  private onFrame(frame: Float32Array): void {
    if (!this.context) return;
    const frameMs = (frame.length / this.context.sampleRate) * 1000;
    const level = rms(frame);
    this.level.set(level);
    this.loudest = Math.max(this.loudest, level);
    if (this.micSilent() && level > 0.0005) this.micSilent.set(false);
    if (this.paused) return;

    if (this.capturing) {
      this.turn.push(frame);
    } else {
      this.preRoll.push(frame);
      while (this.preRoll.length * frameMs > PRE_ROLL_MS) this.preRoll.shift();
    }

    const event = this.detector.push(level, frameMs);
    if (event === 'speech-start') {
      this.capturing = true;
      this.turn = this.preRoll;
      this.preRoll = [];
      this.onSpeechStart();
    } else if (event === 'speech-end') {
      this.capturing = false;
      const wav = toWav(this.turn, this.context.sampleRate);
      this.turn = [];
      this.onTurn(wav);
    } else if (event === 'discard') {
      this.capturing = false;
      this.turn = [];
      this.onDiscard();
    }
  }
}
