"""Builds the reminder list: bills, deadlines, interviews and appointments coming up."""
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from atlas.insights import upcoming_deadlines
from atlas.models import EmailInsight


@dataclass
class Reminder:
    day: date
    kind: str        # "deadline" or "event"
    text: str
    trust: str
    email_id: int


def _when(day: date, today: date) -> str:
    days = (day - today).days
    return "today" if days == 0 else "tomorrow" if days == 1 else f"in {days} days"


def build_reminders(session: Session, today: date | None = None, horizon: int = 7) -> list[Reminder]:
    today = today or date.today()
    reminders: list[Reminder] = []
    deadline_keys: set[tuple[int, date]] = set()  # (email, day) pairs already listed as a deadline

    for i in upcoming_deadlines(session, days=horizon, today=today):
        what = i.company or i.category.replace("_", " ")
        amount = f" ${i.amount:,.2f}" if i.amount is not None else ""
        check = " (please confirm)" if i.trust == "review" else ""
        reminders.append(Reminder(i.due_date, "deadline",
                                  f"{what}{amount} due {i.due_date:%a %b %d} ({_when(i.due_date, today)}){check}",
                                  i.trust, i.email_id))
        deadline_keys.add((i.email_id, i.due_date))

    events = session.scalars(
        select(EmailInsight).options(joinedload(EmailInsight.email))
        .where(EmailInsight.event_at.is_not(None))
        .where(EmailInsight.category != "suspicious")
    ).all()
    for i in events:
        day = i.event_at.date()
        if (i.email_id, day) in deadline_keys:
            continue  # same email, same day as a deadline: show it once, not twice
        if today <= day <= today + timedelta(days=horizon):
            what = i.category.replace("_", " ").capitalize()
            who = f" with {i.company}" if i.company else ""
            reminders.append(Reminder(day, "event",
                                      f"{what}{who} on {i.event_at:%a %b %d at %H:%M} ({_when(day, today)})",
                                      i.trust, i.email_id))

    return sorted(reminders, key=lambda r: r.day)