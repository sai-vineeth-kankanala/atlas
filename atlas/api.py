"""Web API. Run with: uvicorn atlas.api:app --reload  (then open http://localhost:8000/docs)

Security notes:
- Runs on your own computer only (uvicorn listens on 127.0.0.1 by default).
- Only the Angular dashboard (localhost:4200) may call it from a browser (CORS + WebSocket origin check).
- Only requests addressed to this computer are answered (host check), so a website can't reach your
  emails by pointing its own domain name at 127.0.0.1 ("DNS rebinding").
- Everything here only READS data. There are no endpoints that send, pay or delete anything.
"""
import asyncio
import logging
from collections.abc import Callable, Iterator
from datetime import date

from fastapi import Depends, FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from atlas.db import create_session_factory
from atlas.insights import list_insights, upcoming_deadlines
from atlas.job_tracker import list_jobs
from atlas.models import Email, EmailInsight, JobApplication
from atlas.reminders import build_reminders
from atlas.repository import count_emails, recent_emails
from atlas.voice import MAX_AUDIO_BYTES, get_transcriber

log = logging.getLogger("atlas.api")

DASHBOARD_ORIGINS = ["http://localhost:4200", "http://127.0.0.1:4200"]
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "testserver"]  # "testserver" is the name the tests use
OPEN_STATUSES = {"applied", "recruiter_contact", "assessment", "interview"}

app = FastAPI(title="Atlas", version="0.5.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=DASHBOARD_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=ALLOWED_HOSTS)

_session_factory: sessionmaker | None = None


def get_session_factory() -> sessionmaker:
    global _session_factory
    if _session_factory is None:
        _session_factory = create_session_factory()
    return _session_factory


def get_session(factory: sessionmaker = Depends(get_session_factory)) -> Iterator[Session]:
    with factory() as session:
        yield session


def get_assistant_factory() -> Callable:
    """Returns a function that builds the assistant (tests replace this with a fake)."""
    from atlas.assistant import create_assistant

    return create_assistant


def insight_to_dict(i: EmailInsight) -> dict:
    return {
        "email_id": i.email_id,
        "from": i.email.sender,
        "subject": i.email.subject,
        "category": i.category,
        "summary": i.summary,
        "company": i.company,
        "role": i.role,
        "amount": i.amount,
        "currency": i.currency,
        "due_date": i.due_date,
        "event_at": i.event_at,
        "meeting_link": i.meeting_link,
        "action_needed": i.action_needed,
        "confidence": i.confidence,
        "trust": i.trust,
        "trust_notes": i.trust_notes,
        "evidence": i.evidence,  # exact quotes, so the dashboard can highlight the proof
    }


def job_to_dict(j: JobApplication) -> dict:
    return {"company": j.company, "role": j.role, "status": j.status, "first_seen": j.first_seen,
            "last_update": j.last_update, "timeline": j.timeline}


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/dashboard")
def dashboard(session: Session = Depends(get_session)) -> dict:
    """Everything the home screen needs, in one call."""
    jobs = list_jobs(session)
    trust_counts = dict(session.execute(
        select(EmailInsight.trust, func.count()).group_by(EmailInsight.trust)).all())
    suspicious = session.scalar(select(func.count()).select_from(EmailInsight)
                                .where(EmailInsight.category == "suspicious")) or 0
    return {
        "today": date.today(),
        "reminders": [{"day": r.day, "kind": r.kind, "text": r.text, "trust": r.trust, "email_id": r.email_id}
                      for r in build_reminders(session, horizon=7)],
        "upcoming": [insight_to_dict(i) for i in upcoming_deadlines(session, 30)],
        "open_jobs": [job_to_dict(j) for j in jobs if j.status in OPEN_STATUSES],
        "offers": [job_to_dict(j) for j in jobs if j.status == "offer"],  # need YOUR decision
        "closed_jobs": [job_to_dict(j) for j in jobs if j.status == "rejected"],
        "stats": {
            "emails": count_emails(session),
            "verified": trust_counts.get("verified", 0),
            "check": trust_counts.get("check", 0),
            "review": trust_counts.get("review", 0),
            "suspicious": suspicious,
        },
    }


@app.get("/emails")
def list_emails(limit: int = 50, session: Session = Depends(get_session)) -> list[dict]:
    """Latest emails: header fields only. Email bodies are never returned in lists."""
    return [
        {
            "id": e.id,
            "from": e.sender,
            "subject": e.subject,
            "received_at": e.received_at,
            "source": e.source,
            "processed": e.processed,
        }
        for e in recent_emails(session, limit=min(max(limit, 1), 200))
    ]


@app.get("/emails/{email_id}/proof")
def email_proof(email_id: int, session: Session = Depends(get_session)) -> dict:
    """One email plus the quotes the AI relied on, so the dashboard can highlight the proof."""
    email = session.get(Email, email_id)
    if email is None:
        raise HTTPException(status_code=404, detail="Email not found")
    insight = email.insight
    return {
        "email_id": email.id,
        "from": email.sender,
        "subject": email.subject,
        "received_at": email.received_at,
        "body": (email.body or email.snippet or "")[:20000],
        "category": insight.category if insight else None,
        "summary": insight.summary if insight else None,
        "trust": insight.trust if insight else None,
        "trust_notes": insight.trust_notes if insight else [],
        "evidence": insight.evidence if insight else {},
    }


@app.get("/insights")
def get_insights(category: str | None = None, limit: int = 100,
                 session: Session = Depends(get_session)) -> list[dict]:
    """What the AI found in each email, with trust level and evidence."""
    return [insight_to_dict(i) for i in list_insights(session, category, min(max(limit, 1), 200))]


@app.get("/upcoming")
def get_upcoming(days: int = 14, session: Session = Depends(get_session)) -> list[dict]:
    """Bills and deadlines due in the next N days, soonest first."""
    return [insight_to_dict(i) for i in upcoming_deadlines(session, min(max(days, 1), 365))]


@app.get("/jobs")
def get_jobs(status: str | None = None, session: Session = Depends(get_session)) -> list[dict]:
    """Job tracker: one row per company with its status and timeline."""
    return [job_to_dict(j) for j in list_jobs(session, status)]


@app.get("/reminders")
def get_reminders(days: int = 7, session: Session = Depends(get_session)) -> list[dict]:
    """Deadlines, interviews and appointments in the next N days."""
    return [{"day": r.day, "kind": r.kind, "text": r.text, "trust": r.trust, "email_id": r.email_id}
            for r in build_reminders(session, horizon=min(max(days, 1), 60))]


@app.post("/voice/transcribe")
async def transcribe(request: Request, transcriber=Depends(get_transcriber)) -> dict:
    """Turn a short voice recording (the raw audio file as the request body) into text.
    The audio is processed in memory and never saved or logged."""
    received = bytearray()
    async for chunk in request.stream():  # stop reading as soon as it's too big
        received.extend(chunk)
        if len(received) > MAX_AUDIO_BYTES:
            raise HTTPException(status_code=413, detail="Recording is too long.")
    if not received:
        raise HTTPException(status_code=400, detail="No audio received.")
    audio = bytes(received)
    try:
        text = await run_in_threadpool(transcriber.transcribe, audio)  # slow work, off the main thread
    except Exception:  # noqa: BLE001
        log.exception("Transcription failed")
        raise HTTPException(status_code=422, detail="Could not understand the audio.")
    return {"text": text}


class Question(BaseModel):
    question: str


@app.post("/ask")
def ask(body: Question, session: Session = Depends(get_session),
        assistant_factory: Callable = Depends(get_assistant_factory)) -> dict:
    """Ask Atlas a question. Returns the answer and every step the AI took."""
    steps: list[str] = []
    answer = assistant_factory().ask(body.question[:500], session, on_step=steps.append)
    return {"answer": answer, "steps": steps}


@app.websocket("/ws/ask")
async def ask_live(ws: WebSocket, factory: sessionmaker = Depends(get_session_factory),
                   assistant_factory: Callable = Depends(get_assistant_factory)) -> None:
    """Live conversation with Atlas. Each agent step is sent the moment it happens.

    Browser sends:  {"question": "...", "voice": true|false}   or   {"type": "reset"}
    Server sends:   {"type": "step", "text": ...} (many), then {"type": "answer", "text": ...}
                    or {"type": "error", "text": ...}
    The connection remembers the conversation, so follow-up questions work ("and the one after?").
    The memory lives only in this connection: it is never saved and is gone when the page closes.
    """
    origin = ws.headers.get("origin")
    if origin is not None and origin not in DASHBOARD_ORIGINS:
        await ws.close(code=1008)  # another website is trying to connect: refuse
        return
    await ws.accept()
    loop = asyncio.get_running_loop()
    history: list[dict] = []
    try:
        while True:
            try:
                data = await ws.receive_json()
            except ValueError:  # not JSON
                data = None
            if not isinstance(data, dict):
                await ws.send_json({"type": "error", "text": "Atlas didn't understand that message."})
                continue
            if data.get("type") == "reset":
                history.clear()
                continue
            question = str(data.get("question", "")).strip()[:500]
            spoken = bool(data.get("voice"))
            if not question:
                await ws.send_json({"type": "error", "text": "Please type a question."})
                continue

            queue: asyncio.Queue = asyncio.Queue()

            def on_step(text: str) -> None:  # runs in the worker thread
                loop.call_soon_threadsafe(queue.put_nowait, {"type": "step", "text": text})

            def run() -> str:  # the AI call is slow and blocking, so it runs in a thread
                with factory() as session:
                    return assistant_factory().ask(question, session, on_step=on_step,
                                                   history=list(history), spoken=spoken)

            task = loop.run_in_executor(None, run)
            while not task.done() or not queue.empty():
                try:
                    await ws.send_json(await asyncio.wait_for(queue.get(), timeout=0.1))
                except asyncio.TimeoutError:
                    pass
            try:
                answer = task.result()
            except Exception:  # noqa: BLE001
                log.exception("Live ask failed")
                await ws.send_json({"type": "error",
                                    "text": "Atlas couldn't answer. Is Ollama running?"})
                continue
            history.extend([{"role": "user", "content": question},
                            {"role": "assistant", "content": answer}])
            await ws.send_json({"type": "answer", "text": answer})
    except WebSocketDisconnect:
        return
