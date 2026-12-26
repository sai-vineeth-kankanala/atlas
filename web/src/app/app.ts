import { CurrencyPipe, DatePipe } from '@angular/common';
import { Component, OnDestroy, OnInit, computed, inject, signal } from '@angular/core';
import { AtlasApi } from './atlas-api';
import { Conversation } from './conversation';
import { highlight, quotesFrom } from './highlight';
import { Dashboard, Proof, Trust } from './models';
import { Voice } from './voice';

export interface ChatTurn {
  who: 'you' | 'atlas';
  text: string;
  steps: string[];
  error?: boolean;
}

export type VoiceMode = 'off' | 'listening' | 'hearing' | 'thinking' | 'speaking';

const MODE_LABELS: Record<VoiceMode, string> = {
  off: 'Start a conversation',
  listening: 'Listening... just talk',
  hearing: 'Hearing you...',
  thinking: 'Thinking...',
  speaking: 'Speaking... talk to interrupt',
};

/** Says what's actually wrong with the microphone, so you know what to fix. */
function micProblem(error: unknown): string {
  const name = error instanceof Error || error instanceof DOMException ? error.name : '';
  if (name === 'NotAllowedError') {
    return 'Microphone is blocked. Allow it in the browser (lock icon in the address bar).';
  }
  if (name === 'NotFoundError') return 'No microphone was found. Plug one in and try again.';
  return 'Could not start the microphone. Check that no other app is using it, then try again.';
}

const STAGES = [
  { key: 'applied', label: 'Applied' },
  { key: 'recruiter_contact', label: 'Recruiter' },
  { key: 'assessment', label: 'Assessment' },
  { key: 'interview', label: 'Interview' },
];

@Component({
  selector: 'app-root',
  imports: [DatePipe, CurrencyPipe],
  templateUrl: './app.html',
  styleUrl: './app.css',
  host: { '(document:keydown.escape)': 'closeProof()' },
})
export class App implements OnInit, OnDestroy {
  private readonly api = inject(AtlasApi);
  private readonly voice = inject(Voice);
  private readonly mic = inject(Conversation);

  // Dashboard data
  readonly data = signal<Dashboard | null>(null);
  readonly loadError = signal('');
  readonly pipeline = computed(() => {
    const jobs = this.data()?.open_jobs ?? [];
    return STAGES.map((s) => ({ ...s, jobs: jobs.filter((j) => j.status === s.key) }));
  });

  // Proof popup
  readonly proof = signal<Proof | null>(null);
  readonly segments = computed(() => {
    const p = this.proof();
    return p ? highlight(p.body, quotesFrom(p.evidence)) : [];
  });

  // Conversation with Atlas: typed or spoken, Atlas remembers earlier turns
  readonly question = signal('');
  readonly chat = signal<ChatTurn[]>([]);
  readonly asking = signal(false);
  readonly suggestions = [
    'What bills are due this week?',
    'Which job applications are still open?',
    'When is my next interview?',
  ];

  // Hands-free voice conversation
  readonly mode = signal<VoiceMode>('off');
  readonly voiceError = signal('');
  private starting = false; // waiting for microphone permission
  readonly micLevel = this.mic.level;
  readonly micSilent = this.mic.micSilent;
  readonly modeLabel = computed(() => MODE_LABELS[this.mode()]);

  ngOnInit(): void {
    this.load();
  }

  ngOnDestroy(): void {
    this.endConversation();
  }

  load(): void {
    this.loadError.set('');
    this.api.dashboard().subscribe({
      next: (d) => this.data.set(d),
      error: () => this.loadError.set('Cannot reach the Atlas API. Start it with: uvicorn atlas.api:app --reload'),
    });
  }

  openProof(emailId: number): void {
    this.api.proof(emailId).subscribe({
      next: (p) => this.proof.set(p),
      error: () => this.loadError.set('Could not open that email. Is the Atlas API running?'),
    });
  }

  closeProof(): void {
    this.proof.set(null);
  }

  /** Ask Atlas something. Steps appear live under the answer; spoken answers are read aloud. */
  ask(text?: string, spoken = false): void {
    const q = (text ?? this.question()).trim();
    if (!q || this.asking()) return;
    if (!spoken) this.question.set('');
    this.asking.set(true);
    this.chat.update((c) => [...c, { who: 'you', text: q, steps: [] }, { who: 'atlas', text: '', steps: [] }]);
    this.api.askLive(q, spoken).subscribe({
      next: (m) => {
        if (m.type === 'step') this.updateReply((r) => ({ ...r, steps: [...r.steps, m.text] }));
        else this.updateReply((r) => ({ ...r, text: m.text, error: m.type === 'error' }));
        if (m.type !== 'step' && spoken) void this.speakReply(m.text);
      },
      complete: () => this.asking.set(false),
    });
  }

  newConversation(): void {
    if (this.asking()) return; // the answer on its way still needs its bubble
    this.chat.set([]);
    this.api.resetConversation();
  }

  /** Start talking with Atlas hands-free: it listens, answers out loud, and you can interrupt it. */
  async startConversation(): Promise<void> {
    if (this.mode() !== 'off' || this.starting) return;
    this.starting = true;
    this.voiceError.set('');
    this.mic.onSpeechStart = () => this.onSpeechStart();
    this.mic.onTurn = (wav) => this.onTurn(wav);
    this.mic.onDiscard = () => this.backToListening();
    try {
      await this.mic.start();
    } catch (error) {
      this.voiceError.set(micProblem(error));
      return;
    } finally {
      this.starting = false;
    }
    this.mode.set('speaking');
    this.mic.setAtlasSpeaking(true);
    await this.sayAloud("Hi, I'm listening. What can I help you with?");
  }

  endConversation(): void {
    if (this.mode() === 'off') return;
    this.mic.stop();
    this.voice.stopSpeaking();
    this.mode.set('off');
  }

  private onSpeechStart(): void {
    if (this.mode() === 'speaking') this.voice.stopSpeaking(); // you interrupted Atlas: it stops talking
    this.mic.setAtlasSpeaking(false);
    this.mode.set('hearing');
  }

  private onTurn(wav: Blob): void {
    this.voiceError.set('');
    this.mode.set('thinking');
    this.mic.pause(true);
    this.api.transcribe(wav).subscribe({
      next: ({ text }) => {
        if (!text || this.mode() === 'off') {
          this.backToListening();
          return;
        }
        if (this.asking()) {
          this.voiceError.set('Atlas is still answering your last question. Please ask again in a moment.');
          this.backToListening();
          return;
        }
        this.ask(text, true);
      },
      error: () => {
        this.voiceError.set('Could not turn your voice into text. Is the Atlas API running?');
        this.backToListening();
      },
    });
  }

  private async speakReply(text: string): Promise<void> {
    if (this.mode() === 'off') return;
    this.mode.set('speaking');
    this.mic.pause(false); // listen while speaking, so you can interrupt
    this.mic.setAtlasSpeaking(true);
    await this.sayAloud(text);
  }

  /** Speaks, then listens again, unless you already interrupted (then your words are being recorded). */
  private async sayAloud(text: string): Promise<void> {
    const spoken = await this.voice.speak(text);
    if (!spoken) this.voiceError.set('No offline English voice is installed, so Atlas can only answer in text.');
    if (this.mode() === 'speaking') this.backToListening();
  }

  private backToListening(): void {
    if (this.mode() === 'off') return;
    this.mic.setAtlasSpeaking(false);
    this.mic.pause(false);
    this.mode.set('listening');
  }

  private updateReply(change: (reply: ChatTurn) => ChatTurn): void {
    this.chat.update((c) => [...c.slice(0, -1), change(c[c.length - 1])]);
  }

  daysLeft(day: string): number {
    const today = this.data()?.today ?? day;
    return Math.round((Date.parse(day) - Date.parse(today)) / 86_400_000);
  }

  trustLabel(trust: Trust | null): string {
    return trust === 'verified' ? 'Verified' : trust === 'check' ? 'Check' : 'Needs review';
  }
}
