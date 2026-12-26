import { TestBed } from '@angular/core/testing';
import { of } from 'rxjs';
import { App } from './app';
import { AtlasApi } from './atlas-api';
import { Dashboard } from './models';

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
