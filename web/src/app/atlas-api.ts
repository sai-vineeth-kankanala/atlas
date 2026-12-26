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

  /** Ask a question and receive every agent step live, then the answer. */
  askLive(question: string): Observable<LiveMessage> {
    return new Observable<LiveMessage>((subscriber) => {
      const ws = new WebSocket(LIVE);
      ws.onopen = () => ws.send(JSON.stringify({ question }));
      ws.onmessage = (event) => {
        const message = JSON.parse(event.data) as LiveMessage;
        subscriber.next(message);
        if (message.type !== 'step') {
          subscriber.complete();
          ws.close();
        }
      };
      ws.onerror = () => {
        subscriber.next({ type: 'error', text: 'Cannot reach Atlas. Is the API running?' });
        subscriber.complete();
      };
      return () => ws.close(); // runs if the screen stops listening
    });
  }
}
