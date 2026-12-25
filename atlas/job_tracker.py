"""Builds the job tracker automatically from job-related emails.

Each company gets one row. Its status is the status of its most recent job email, and
its timeline lists every step (applied -> assessment -> interview -> offer/rejected).
"""
import re
from datetime import datetime, timezone

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, joinedload

from atlas.models import EmailInsight, JobApplication

STATUS_BY_CATEGORY = {
    "job_application": "applied",
    "recruiter": "recruiter_contact",
    "assessment": "assessment",
    "interview": "interview",
    "offer": "offer",
    "rejection": "rejected",
}

_SUFFIXES = {"inc", "llc", "ltd", "corp", "corporation", "co", "company", "careers", "hiring",
             "hr", "talent", "team", "recruiting", "acquisition", "group"}


def company_key(company: str | None, sender: str | None) -> str | None:
    """Normalize 'Fabrikam, Inc.' / 'Fabrikam Careers' / careers@fabrikam.example -> 'fabrikam'."""
    name = company
    if not name and sender:
        match = re.search(r"@([\w-]+)\.", sender)
        name = match.group(1) if match else None
    if not name:
        return None
    words = [w for w in re.sub(r"[^a-z0-9 ]", " ", name.lower()).split() if w not in _SUFFIXES]
    return " ".join(words) or None


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def rebuild_job_tracker(session: Session) -> int:
    """Recompute every job application from the saved insights. Safe to run any time."""
    insights = session.scalars(
        select(EmailInsight)
        .options(joinedload(EmailInsight.email))
        .where(EmailInsight.category.in_(list(STATUS_BY_CATEGORY)))
    ).all()

    groups: dict[str, list[EmailInsight]] = {}
    for i in insights:
        key = company_key(i.company, i.email.sender)
        if key:
            groups.setdefault(key, []).append(i)

    session.execute(delete(JobApplication))
    for key, items in groups.items():
        items.sort(key=lambda i: _aware(i.email.received_at))
        latest = items[-1]
        session.add(JobApplication(
            company_key=key,
            company=next((i.company for i in reversed(items) if i.company), key.title()),
            role=next((i.role for i in reversed(items) if i.role), None),
            status=STATUS_BY_CATEGORY[latest.category],
            first_seen=_aware(items[0].email.received_at),
            last_update=_aware(latest.email.received_at),
            timeline=[
                {
                    "date": _aware(i.email.received_at).isoformat(),
                    "status": STATUS_BY_CATEGORY[i.category],
                    "summary": i.summary,
                    "email_id": i.email_id,
                }
                for i in items
            ],
        ))
    session.flush()
    return len(groups)


def list_jobs(session: Session, status: str | None = None) -> list[JobApplication]:
    query = select(JobApplication).order_by(JobApplication.last_update.desc())
    if status:
        query = query.where(JobApplication.status == status)
    return list(session.scalars(query))


def stale_applications(session: Session, days: int = 14, now: datetime | None = None) -> list[JobApplication]:
    """Applications with no news for N days (good candidates for a follow-up)."""
    now = now or datetime.now(timezone.utc)
    return [
        j for j in list_jobs(session)
        if j.status in {"applied", "assessment", "interview"} and (now - _aware(j.last_update)).days >= days
    ]