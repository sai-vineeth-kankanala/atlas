"""Turning AI analyses into saved insights, and reading them back."""
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from atlas.models import Email, EmailInsight
from atlas.verification import parse_date, parse_datetime, verify


def unprocessed_emails(session: Session, limit: int = 50) -> list[Email]:
    return list(
        session.scalars(
            select(Email).where(Email.processed.is_(False)).order_by(Email.received_at.desc()).limit(limit)
        )
    )


def save_insight(session: Session, email: Email, analysis: dict, model: str) -> EmailInsight:
    """Check the AI's answer, store it, and mark the email as processed."""
    trust, notes = verify(analysis, email.body or "")
    insight = EmailInsight(
        email_id=email.id,
        category=analysis["category"],
        confidence=float(analysis["confidence"]),
        summary=analysis["summary"],
        company=analysis.get("company"),
        role=analysis.get("role"),
        amount=analysis.get("amount"),
        currency=analysis.get("currency"),
        due_date=parse_date(analysis.get("due_date")),
        event_at=parse_datetime(analysis.get("event_at")),
        meeting_link=analysis.get("meeting_link"),
        action_needed=bool(analysis.get("action_needed")) and analysis["category"] != "suspicious",
        evidence=analysis.get("evidence") or {},
        trust=trust,
        trust_notes=notes,
        model=model,
    )
    session.add(insight)
    email.processed = True
    session.flush()
    return insight


def list_insights(session: Session, category: str | None = None, limit: int = 100) -> list[EmailInsight]:
    query = select(EmailInsight).options(joinedload(EmailInsight.email))
    if category:
        query = query.where(EmailInsight.category == category)
    query = query.join(EmailInsight.email).order_by(Email.received_at.desc()).limit(limit)
    return list(session.scalars(query))


def upcoming_deadlines(session: Session, days: int = 14, today: date | None = None) -> list[EmailInsight]:
    """Bills and tasks due in the next N days, soonest first. Suspicious emails are never included."""
    today = today or date.today()
    query = (
        select(EmailInsight)
        .options(joinedload(EmailInsight.email))
        .where(EmailInsight.due_date.is_not(None))
        .where(EmailInsight.due_date >= today)
        .where(EmailInsight.due_date <= today + timedelta(days=days))
        .where(EmailInsight.category != "suspicious")
        .order_by(EmailInsight.due_date)
    )
    return list(session.scalars(query))

def reverify_all(session: Session) -> int:
    """Run the verification rules again on every stored result, without calling the AI.
    Use after improving the rules. Returns how many results changed trust level."""
    changed = 0
    for insight in session.scalars(select(EmailInsight)).all():
        analysis = {
            "confidence": insight.confidence,
            "amount": insight.amount,
            "due_date": insight.due_date.isoformat() if insight.due_date else None,
            "event_at": insight.event_at.isoformat() if insight.event_at else None,
            "evidence": dict(insight.evidence or {}),
        }
        trust, notes = verify(analysis, insight.email.body or "")
        if trust != insight.trust:
            changed += 1
        insight.trust, insight.trust_notes, insight.evidence = trust, notes, analysis["evidence"]
    session.flush()
    return changed
