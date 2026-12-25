"""Database tables."""
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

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
    processed: Mapped[bool] = mapped_column(Boolean, default=False)  # set by the AI in Week 2
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())