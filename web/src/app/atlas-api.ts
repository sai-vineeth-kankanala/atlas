import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import { Dashboard, LiveMessage, Proof } from './models';

// '/api' goes to the Python API through the Angular dev proxy (see proxy.conf.json),
// so the page and the API share one address and no port is hard-coded here.
const API = '/api';
const LIVE = `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/api/ws/ask`;

/** Talks to the Atlas Python API. Everything here only reads data. */
@Injectable({ providedIn: 'root' })
export class AtlasApi {
  private readonly http = inject(HttpClient);

  dashboard(): Observable<Dashboard> {
    return this.http.get<Dashboard>(`${API}/dashboard`);
  }

  proof(emailId: number): Observable<Proof> {
    return this.http.get<Proof>(`${API}/emails/${emailId}/proof`);
  }

  /** Send a voice recording; get back the words that were spoken. */
  transcribe(audio: Blob): Observable<{ text: string }> {
    return this.http.post<{ text: string }>(`${API}/voice/transcribe`, audio, {
      headers: { 'Content-Type': audio.type || 'audio/webm' },
    });
  }

  /**
   * Ask a question and receive every agent step live, then the answer.
   * One connection is kept open, so Atlas remembers the conversation for follow-up questions.
   */
  askLive(question: string, voice = false): Observable<LiveMessage> {
    return new Observable<LiveMessage>((subscriber) => {
      this.listener = (message) => {
        subscriber.next(message);
        if (message.type !== 'step') {
          this.listener = null;
          subscriber.complete();
        }
      };
      this.connect()
        .then((ws) => ws.send(JSON.stringify({ question, voice })))
        .catch(() => this.listener?.({ type: 'error', text: 'Cannot reach Atlas. Is the API running?' }));
    });
  }

  /** Forget the conversation so far (start fresh). */
  resetConversation(): void {
    if (this.socket?.readyState === WebSocket.OPEN) this.socket.send(JSON.stringify({ type: 'reset' }));
  }

  private socket: WebSocket | null = null;
  private listener: ((message: LiveMessage) => void) | null = null;

  private connect(): Promise<WebSocket> {
    if (this.socket?.readyState === WebSocket.OPEN) return Promise.resolve(this.socket);
    return new Promise((resolve, reject) => {
      const ws = new WebSocket(LIVE);
      ws.onopen = () => {
        this.socket = ws;
        resolve(ws);
      };
      ws.onerror = () => reject(new Error('Atlas API unreachable'));
      ws.onmessage = (event) => this.listener?.(JSON.parse(event.data) as LiveMessage);
      ws.onclose = () => {
        if (this.socket === ws) this.socket = null;
        this.listener?.({ type: 'error', text: 'The connection to Atlas closed. Try again.' });
      };
    });
  }
}
