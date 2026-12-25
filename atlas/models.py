"""Database tables."""
from datetime import date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from atlas.db import Base


class Email(Base):
    """One email, copied from Gmail (or a synthetic sample)."""

    __tablename__ = "emails"

    id: Mapped[int] = mapped_column(primary_key=True)
    gmail_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)  # Gmail's message ID
    thread_id: Mapped[str | None] = mapped_column(String(64))
    sender: Mapped[str | None] = mapped_column(String(320))
    subject: Mapped[str | None] = mapped_column(String(998))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    snippet: Mapped[str | None] = mapped_column(Text)
    body: Mapped[str | None] = mapped_column(Text)  # stored in the DB only, never logged
    labels: Mapped[list] = mapped_column(JSON, default=list)
    source: Mapped[str] = mapped_column(String(20), default="gmail")  # "gmail" or "sample"
    processed: Mapped[bool] = mapped_column(Boolean, default=False)  # True once the AI has analyzed it
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    insight: Mapped["EmailInsight | None"] = relationship(back_populates="email", uselist=False)


class EmailInsight(Base):
    """What the AI understood from one email, plus how much we trust it."""

    __tablename__ = "email_insights"

    id: Mapped[int] = mapped_column(primary_key=True)
    email_id: Mapped[int] = mapped_column(ForeignKey("emails.id"), unique=True, index=True)
    category: Mapped[str] = mapped_column(String(30), index=True)
    confidence: Mapped[float] = mapped_column(Float)
    summary: Mapped[str] = mapped_column(Text)
    company: Mapped[str | None] = mapped_column(String(200))
    role: Mapped[str | None] = mapped_column(String(200))
    amount: Mapped[float | None] = mapped_column(Float)
    currency: Mapped[str | None] = mapped_column(String(3))
    due_date: Mapped[date | None] = mapped_column(Date, index=True)
    event_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    meeting_link: Mapped[str | None] = mapped_column(String(500))
    action_needed: Mapped[bool] = mapped_column(Boolean, default=False)
    evidence: Mapped[dict] = mapped_column(JSON, default=dict)  # exact quotes the AI relied on
    trust: Mapped[str] = mapped_column(String(10), index=True)  # "verified", "check" or "review"
    trust_notes: Mapped[list] = mapped_column(JSON, default=list)  # why it isn't "verified"
    model: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    email: Mapped[Email] = relationship(back_populates="insight")

    

class JobApplication(Base):
    """One company you're in a hiring process with, built automatically from job emails."""

    __tablename__ = "job_applications"

    id: Mapped[int] = mapped_column(primary_key=True)
    company_key: Mapped[str] = mapped_column(String(200), unique=True, index=True)  # normalized name
    company: Mapped[str] = mapped_column(String(200))  # display name
    role: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(30), index=True)
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_update: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    timeline: Mapped[list] = mapped_column(JSON, default=list)  # [{date, status, summary, email_id}]