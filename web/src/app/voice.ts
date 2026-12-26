import { Injectable } from '@angular/core';

const VOICES_WAIT_MS = 1000; // browsers load the list of voices in the background

/** Reads Atlas's answers aloud with a voice installed on this computer (never a cloud voice). */
@Injectable({ providedIn: 'root' })
export class Voice {
  private turn = 0; // goes up on every speak/stop, so an outdated request never starts talking

  /**
   * Speaks the text. Resolves when it finishes or is interrupted.
   * Resolves to false if this computer has no offline English voice: answers can contain private
   * details, so they are never sent to an online voice instead.
   */
  async speak(text: string): Promise<boolean> {
    if (!('speechSynthesis' in window)) return false;
    this.stopSpeaking();
    if (!text) return true;
    const turn = this.turn;
    const voice = await this.localVoice();
    if (turn !== this.turn) return true; // interrupted while waiting for the voices
    if (!voice) return false;
    return new Promise((resolve) => {
      const utterance = new SpeechSynthesisUtterance(text);
      utterance.voice = voice;
      utterance.lang = voice.lang;
      utterance.rate = 1.05;
      utterance.onend = () => resolve(true);
      utterance.onerror = () => resolve(true);
      speechSynthesis.speak(utterance);
    });
  }

  stopSpeaking(): void {
    this.turn++;
    if ('speechSynthesis' in window) speechSynthesis.cancel();
  }

  private async localVoice(): Promise<SpeechSynthesisVoice | undefined> {
    if (!speechSynthesis.getVoices().length) {
      await new Promise<void>((resolve) => {
        const done = () => {
          clearTimeout(timer);
          speechSynthesis.removeEventListener('voiceschanged', done);
          resolve();
        };
        const timer = setTimeout(done, VOICES_WAIT_MS);
        speechSynthesis.addEventListener('voiceschanged', done);
      });
    }
    return speechSynthesis.getVoices().find((v) => v.localService && v.lang.startsWith('en'));
  }
}
