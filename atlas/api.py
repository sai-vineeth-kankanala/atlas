"""Web API. Run with: uvicorn atlas.api:app --reload  (then open http://localhost:8000/docs)

Security notes:
- Runs on your own computer only (uvicorn listens on 127.0.0.1 by default).
- Only the Angular dashboard (localhost:4200) may call it from a browser (CORS + WebSocket origin check).
- Everything here only READS data. There are no endpoints that send, pay or delete anything.
"""
import asyncio
import logging
from collections.abc import Callable, Iterator
from datetime import date

from fastapi import Depends, FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from atlas.db import create_session_factory
from atlas.insights import list_insights, upcoming_deadlines
from atlas.job_tracker import list_jobs
from atlas.models import Email, EmailInsight, JobApplication
from atlas.reminders import build_reminders
from atlas.repository import count_emails, recent_emails

log = logging.getLogger("atlas.api")

DASHBOARD_ORIGINS = ["http://localhost:4200", "http://127.0.0.1:4200"]
OPEN_STATUSES = {"applied", "recruiter_contact", "assessment", "interview"}

app = FastAPI(title="Atlas", version="0.4.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=DASHBOARD_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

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
    """Live version of /ask: sends each agent step the moment it happens.

    Browser sends:  {"question": "..."}
    Server sends:   {"type": "step", "text": ...} (many), then {"type": "answer", "text": ...}
                    or {"type": "error", "text": ...}
    """
    origin = ws.headers.get("origin")
    if origin is not None and origin not in DASHBOARD_ORIGINS:
        await ws.close(code=1008)  # another website is trying to connect: refuse
        return
    await ws.accept()
    loop = asyncio.get_running_loop()
    try:
        while True:
            data = await ws.receive_json()
            question = str(data.get("question", "")).strip()[:500]
            if not question:
                await ws.send_json({"type": "error", "text": "Please type a question."})
                continue

            queue: asyncio.Queue = asyncio.Queue()

            def on_step(text: str) -> None:  # runs in the worker thread
                loop.call_soon_threadsafe(queue.put_nowait, {"type": "step", "text": text})

            def run() -> str:  # the AI call is slow and blocking, so it runs in a thread
                with factory() as session:
                    return assistant_factory().ask(question, session, on_step=on_step)

            task = loop.run_in_executor(None, run)
            while not task.done() or not queue.empty():
                try:
                    await ws.send_json(await asyncio.wait_for(queue.get(), timeout=0.1))
                except asyncio.TimeoutError:
                    pass
            try:
                await ws.send_json({"type": "answer", "text": task.result()})
            except Exception:  # noqa: BLE001
                log.exception("Live ask failed")
                await ws.send_json({"type": "error",
                                    "text": "Atlas couldn't answer. Is Ollama running?"})
    except WebSocketDisconnect:
        return