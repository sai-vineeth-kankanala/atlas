"""Web API. Run with: uvicorn atlas.api:app --reload  (then open http://localhost:8000/docs)"""
from collections.abc import Iterator

from fastapi import Depends, FastAPI
from sqlalchemy.orm import Session, sessionmaker

from atlas.db import create_session_factory
from atlas.repository import recent_emails

app = FastAPI(title="Atlas", version="0.1.0")
_session_factory: sessionmaker | None = None


def get_session() -> Iterator[Session]:
    global _session_factory
    if _session_factory is None:
        _session_factory = create_session_factory()
    with _session_factory() as session:
        yield session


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