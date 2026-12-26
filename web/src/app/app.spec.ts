import { TestBed } from '@angular/core/testing';
import { of } from 'rxjs';
import { App } from './app';
import { AtlasApi } from './atlas-api';
import { Dashboard } from './models';
import { Conversation } from './conversation';
import { Voice } from './voice';

const job = (company: string, status: string) => ({
  company, role: 'Engineer', status, first_seen: '2026-12-20T10:00:00Z', last_update: '2026-12-24T10:00:00Z',
  timeline: [{ date: '2026-12-24T10:00:00Z', status, summary: 's', email_id: 1 }],
});

const DASHBOARD: Dashboard = {
  today: '2026-12-25',
  reminders: [{ day: '2026-12-28', kind: 'event', text: 'Interview with Fabrikam', trust: 'verified', email_id: 8 }],
  upcoming: [],
  open_jobs: [job('Fabrikam', 'interview'), job('Contoso', 'applied')],
  offers: [job('Adventure Works', 'offer')],
  closed_jobs: [job('Tailspin', 'rejected')],
  stats: { emails: 17, verified: 16, check: 0, review: 1, suspicious: 1 },
};

describe('App', () => {
  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [App],
      providers: [{ provide: AtlasApi, useValue: { dashboard: () => of(DASHBOARD) } }],
    }).compileComponents();
  });

  it('shows reminders, the job pipeline and offers', async () => {
    const fixture = TestBed.createComponent(App);
    await fixture.whenStable();
    const text = (fixture.nativeElement as HTMLElement).textContent ?? '';
    expect(text).toContain('Interview with Fabrikam');
    expect(text).toContain('Contoso');
    expect(text).toContain('Offer: Adventure Works');
    expect(text).toContain('17 emails');
  });

  it('puts each open job in the right pipeline column', () => {
    const app = TestBed.createComponent(App).componentInstance;
    app.data.set(DASHBOARD);
    const columns = Object.fromEntries(app.pipeline().map((c) => [c.key, c.jobs.map((j) => j.company)]));
    expect(columns['interview']).toEqual(['Fabrikam']);
    expect(columns['applied']).toEqual(['Contoso']);
  });
});

describe('App conversation', () => {
  function setup() {
    const spoken: string[] = [];
    const sent: { question: string; voice: boolean }[] = [];
    let stopped = 0;
    const fakeMic = {
      level: () => 0,
      micSilent: () => false,
      onSpeechStart: () => undefined,
      onTurn: (_wav: Blob) => undefined,
      onDiscard: () => undefined,
      start: async () => undefined,
      stop: () => undefined,
      pause: () => undefined,
      setAtlasSpeaking: () => undefined,
    };
    const fakeVoice = {
      speak: async (text: string) => { spoken.push(text); return true; },
      stopSpeaking: () => { stopped++; },
    };
    const fakeApi = {
      dashboard: () => of(DASHBOARD),
      transcribe: () => of({ text: 'When is my next interview?' }),
      askLive: (question: string, voice: boolean) => {
        sent.push({ question, voice });
        return of({ type: 'step' as const, text: 'Using tool: reminders' },
                  { type: 'answer' as const, text: 'Monday at 2 PM with Fabrikam.' });
      },
      resetConversation: () => undefined,
    };
    TestBed.configureTestingModule({
      imports: [App],
      providers: [
        { provide: AtlasApi, useValue: fakeApi },
        { provide: Voice, useValue: fakeVoice },
        { provide: Conversation, useValue: fakeMic },
      ],
    });
    const app = TestBed.createComponent(App).componentInstance;
    return { app, fakeMic, fakeVoice, spoken, sent, stopped: () => stopped };
  }

  it('greets you, hears a turn, answers out loud and goes back to listening', async () => {
    const { app, fakeMic, spoken, sent } = setup();
    await app.startConversation();
    expect(app.mode()).toBe('listening');

    fakeMic.onSpeechStart();
    expect(app.mode()).toBe('hearing');
    fakeMic.onTurn(new Blob(['audio']));
    await new Promise((r) => setTimeout(r));

    expect(sent).toEqual([{ question: 'When is my next interview?', voice: true }]);
    expect(app.chat().map((t) => t.text)).toEqual(['When is my next interview?', 'Monday at 2 PM with Fabrikam.']);
    expect(app.chat()[1].steps).toEqual(['Using tool: reminders']);
    expect(spoken[spoken.length - 1]).toBe('Monday at 2 PM with Fabrikam.');
    expect(app.mode()).toBe('listening');
  });

  it('stops talking when you interrupt', async () => {
    const { app, fakeMic, stopped } = setup();
    await app.startConversation();
    app.mode.set('speaking');
    fakeMic.onSpeechStart();
    expect(stopped()).toBeGreaterThan(0);
    expect(app.mode()).toBe('hearing');
  });

  it('keeps recording when you interrupt the greeting', async () => {
    const { app, fakeMic, fakeVoice } = setup();
    let finish = (_ok: boolean) => undefined as void;
    fakeVoice.speak = () => new Promise<boolean>((r) => (finish = r));
    const started = app.startConversation();
    await new Promise((r) => setTimeout(r));
    expect(app.mode()).toBe('speaking');
    fakeMic.onSpeechStart();
    finish(true);
    await started;
    expect(app.mode()).toBe('hearing');
  });

  it('goes back to listening after a cough', async () => {
    const { app, fakeMic } = setup();
    await app.startConversation();
    fakeMic.onSpeechStart();
    fakeMic.onDiscard();
    expect(app.mode()).toBe('listening');
  });

  it('does not get stuck when you speak while a typed question is being answered', async () => {
    const { app, fakeMic, sent } = setup();
    await app.startConversation();
    app.asking.set(true);
    fakeMic.onSpeechStart();
    fakeMic.onTurn(new Blob(['audio']));
    expect(sent).toEqual([]);
    expect(app.voiceError()).toContain('still answering');
    expect(app.mode()).toBe('listening');
  });

  it('opens the microphone once even if you double-click', async () => {
    const { app, fakeMic } = setup();
    let starts = 0;
    fakeMic.start = async () => { starts++; return undefined; };
    await Promise.all([app.startConversation(), app.startConversation()]);
    expect(starts).toBe(1);
  });

  it('typed questions are not read aloud', () => {
    const { app, spoken, sent } = setup();
    app.ask('What bills are due this week?');
    expect(sent).toEqual([{ question: 'What bills are due this week?', voice: false }]);
    expect(spoken).toEqual([]);
  });
});
