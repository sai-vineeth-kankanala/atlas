// Shapes of the data the Atlas API sends back.
export type Trust = 'verified' | 'check' | 'review';

export interface Reminder {
  day: string;
  kind: 'deadline' | 'event';
  text: string;
  trust: Trust;
  email_id: number;
}

export interface Insight {
  email_id: number;
  from: string;
  subject: string;
  category: string;
  summary: string;
  company: string | null;
  amount: number | null;
  currency: string | null;
  due_date: string | null;
  trust: Trust;
  trust_notes: string[];
}

export interface Job {
  company: string;
  role: string | null;
  status: string;
  first_seen: string;
  last_update: string;
  timeline: { date: string; status: string; summary: string; email_id: number }[];
}

export interface Dashboard {
  today: string;
  reminders: Reminder[];
  upcoming: Insight[];
  open_jobs: Job[];
  offers: Job[];
  closed_jobs: Job[];
  stats: { emails: number; verified: number; check: number; review: number; suspicious: number };
}

export interface Proof {
  email_id: number;
  from: string;
  subject: string;
  received_at: string;
  body: string;
  summary: string | null;
  trust: Trust | null;
  trust_notes: string[];
  evidence: Record<string, unknown>;
}

export interface LiveMessage {
  type: 'step' | 'answer' | 'error';
  text: string;
}
