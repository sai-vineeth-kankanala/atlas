from datetime import datetime, timedelta, timezone

from atlas.repository import count_emails, existing_gmail_ids, recent_emails, save_email
from atlas.samples import load_samples


def email(gmail_id: str, days_ago: int = 0) -> dict:
    return {
        "gmail_id": gmail_id,
        "thread_id": "t",
        "sender": "a@example.com",
        "subject": f"Email {gmail_id}",
        "received_at": datetime.now(timezone.utc) - timedelta(days=days_ago),
        "snippet": "",
        "body": "",
        "labels": [],
    }


def test_save_skips_duplicates(session):
    assert save_email(session, email("m1")) is True
    assert save_email(session, email("m1")) is False
    session.commit()
    assert count_emails(session) == 1


def test_existing_ids(session):
    save_email(session, email("m1"))
    save_email(session, email("m2"))
    session.commit()
    assert existing_gmail_ids(session, ["m1", "m3"]) == {"m1"}


def test_recent_emails_newest_first(session):
    save_email(session, email("old", days_ago=5))
    save_email(session, email("new", days_ago=0))
    session.commit()
    assert [e.gmail_id for e in recent_emails(session)] == ["new", "old"]


def test_samples_load_and_fill_dates(session):
    now = datetime(2026, 12, 25, tzinfo=timezone.utc)
    samples = load_samples(now=now)
    assert len(samples) == 17
    car = next(s for s in samples if s["gmail_id"] == "sample-001")
    assert "December 30, 2026" in car["body"]  # {date:+5}
    assert "{date" not in car["body"]
    for s in samples:
        save_email(session, s, source="sample")
    session.commit()
    assert count_emails(session) == 17