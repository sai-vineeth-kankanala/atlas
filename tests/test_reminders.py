from datetime import date, datetime, timezone

from atlas.insights import save_insight
from atlas.models import Email
from atlas.reminders import build_reminders

TODAY = date(2026, 12, 25)
RECEIVED = datetime(2026, 12, 24, tzinfo=timezone.utc)


def add(session, gid, analysis, body="b"):
    email = Email(gmail_id=gid, thread_id="t", sender="x@example.com", subject="s", snippet="",
                  body=body, labels=[], received_at=RECEIVED, source="sample")
    session.add(email)
    session.flush()
    save_insight(session, email, analysis, "m")


def test_reminders_list_deadlines_and_events_soonest_first(session):
    add(session, "bill", {"category": "bill", "confidence": 0.95, "summary": "Car loan", "company": "Metro Auto",
                          "amount": 420.0, "due_date": "2026-12-30", "action_needed": True,
                          "evidence": {"amount": "$420.00", "due_date": "December 30"}},
        body="Pay $420.00 by December 30")
    add(session, "interview", {"category": "interview", "confidence": 0.95, "summary": "Interview",
                               "company": "Fabrikam", "event_at": "2026-12-26T14:00", "action_needed": True,
                               "evidence": {"event_at": "December 26 at 2:00 PM"}},
        body="Interview on December 26 at 2:00 PM")
    add(session, "far", {"category": "bill", "confidence": 0.95, "summary": "Insurance", "amount": 684.0,
                         "due_date": "2027-01-20", "action_needed": True,
                         "evidence": {"amount": "$684.00", "due_date": "January 20"}},
        body="$684.00 due January 20")

    items = build_reminders(session, today=TODAY, horizon=7)
    assert [r.kind for r in items] == ["event", "deadline"]
    assert "Fabrikam" in items[0].text and "tomorrow" in items[0].text
    assert "$420.00" in items[1].text and "in 5 days" in items[1].text


def test_scam_never_becomes_a_reminder(session):
    add(session, "scam", {"category": "suspicious", "confidence": 0.95, "summary": "Phishing", "amount": 499.99,
                          "due_date": "2026-12-26", "action_needed": True,
                          "evidence": {"amount": "$499.99", "due_date": "December 26"}},
        body="Pay $499.99 by December 26")
    assert build_reminders(session, today=TODAY) == []


def test_deadline_and_event_from_the_same_email_are_shown_once(session):
    add(session, "assess", {"category": "assessment", "confidence": 0.95, "summary": "Coding test",
                            "company": "Northwind", "due_date": "2026-12-29", "event_at": "2026-12-29T23:59",
                            "action_needed": True,
                            "evidence": {"due_date": "December 29", "event_at": "December 29, 11:59 PM"}},
        body="Complete the test by December 29, 11:59 PM")
    reminders = build_reminders(session, today=TODAY)
    assert len(reminders) == 1
    assert reminders[0].kind == "deadline"