"""Web API. Run with: uvicorn atlas.api:app --reload  (then open http://localhost:8000/docs)"""
from collections.abc import Iterator

from fastapi import Depends, FastAPI
from sqlalchemy.orm import Session, sessionmaker

from atlas.db import create_session_factory
from atlas.insights import list_insights, upcoming_deadlines
from atlas.models import EmailInsight
from atlas.repository import recent_emails

app = FastAPI(title="Atlas", version="0.2.0")
_session_factory: sessionmaker | None = None


def get_session() -> Iterator[Session]:
    global _session_factory
    if _session_factory is None:
        _session_factory = create_session_factory()
    with _session_factory() as session:
        yield session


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


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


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


@app.get("/insights")
def get_insights(category: str | None = None, limit: int = 100,
                 session: Session = Depends(get_session)) -> list[dict]:
    """What the AI found in each email, with trust level and evidence."""
    return [insight_to_dict(i) for i in list_insights(session, category, min(max(limit, 1), 200))]


@app.get("/upcoming")
def get_upcoming(days: int = 14, session: Session = Depends(get_session)) -> list[dict]:
    """Bills and deadlines due in the next N days, soonest first."""
    return [insight_to_dict(i) for i in upcoming_deadlines(session, min(max(days, 1), 365))]