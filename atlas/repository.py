"""Reading and writing emails in the database."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from atlas.models import Email


def existing_gmail_ids(session: Session, ids: list[str]) -> set[str]:
    """Which of these Gmail IDs are already saved (checked in chunks)."""
    found: set[str] = set()
    for i in range(0, len(ids), 500):
        chunk = ids[i : i + 500]
        found.update(session.scalars(select(Email.gmail_id).where(Email.gmail_id.in_(chunk))))
    return found


def save_email(session: Session, data: dict, source: str = "gmail") -> bool:
    """Save one email. Returns False if it was already saved (safe to run sync many times)."""
    if session.scalar(select(Email.id).where(Email.gmail_id == data["gmail_id"])):
        return False
    session.add(Email(**data, source=source))
    session.flush()
    return True


def recent_emails(session: Session, limit: int = 50) -> list[Email]:
    return list(session.scalars(select(Email).order_by(Email.received_at.desc()).limit(limit)))


def count_emails(session: Session) -> int:
    return session.scalar(select(func.count()).select_from(Email)) or 0