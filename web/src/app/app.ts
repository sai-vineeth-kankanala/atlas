import { CurrencyPipe, DatePipe } from '@angular/common';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { AtlasApi } from './atlas-api';
import { highlight, quotesFrom } from './highlight';
import { Dashboard, Proof, Trust } from './models';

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
export class App implements OnInit {
  private readonly api = inject(AtlasApi);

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

  // Ask Atlas (live)
  readonly question = signal('');
  readonly steps = signal<string[]>([]);
  readonly answer = signal('');
  readonly askError = signal('');
  readonly asking = signal(false);
  readonly suggestions = [
    'What bills are due this week?',
    'Which job applications are still open?',
    'When is my next interview?',
  ];

  ngOnInit(): void {
    this.load();
  }

  load(): void {
    this.loadError.set('');
    this.api.dashboard().subscribe({
      next: (d) => this.data.set(d),
      error: () => this.loadError.set('Cannot reach the Atlas API. Start it with: uvicorn atlas.api:app --reload'),
    });
  }

  openProof(emailId: number): void {
    this.api.proof(emailId).subscribe({ next: (p) => this.proof.set(p) });
  }

  closeProof(): void {
    this.proof.set(null);
  }

  ask(text?: string): void {
    const q = (text ?? this.question()).trim();
    if (!q || this.asking()) return;
    this.question.set(q);
    this.steps.set([]);
    this.answer.set('');
    this.askError.set('');
    this.asking.set(true);
    this.api.askLive(q).subscribe({
      next: (m) => {
        if (m.type === 'step') this.steps.update((s) => [...s, m.text]);
        else if (m.type === 'answer') this.answer.set(m.text);
        else this.askError.set(m.text);
      },
      complete: () => this.asking.set(false),
    });
  }

  daysLeft(day: string): number {
    const today = this.data()?.today ?? day;
    return Math.round((Date.parse(day) - Date.parse(today)) / 86_400_000);
  }

  trustLabel(trust: Trust | null): string {
    return trust === 'verified' ? 'Verified' : trust === 'check' ? 'Check' : 'Needs review';
  }
}
