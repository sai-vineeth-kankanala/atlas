"""Synthetic sample emails for tests, evals and demo mode (no real personal data)."""
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

SAMPLES_FILE = Path(__file__).resolve().parent.parent / "samples" / "emails.json"
_DATE_PLACEHOLDER = re.compile(r"\{date:([+-]?\d+)\}")


def _fill_dates(text: str, now: datetime) -> str:
    """Replace {date:+7} with the date 7 days from now, so sample due dates never go stale."""
    return _DATE_PLACEHOLDER.sub(
        lambda m: (now + timedelta(days=int(m.group(1)))).strftime("%B %d, %Y"), text
    )


def load_samples(path: Path = SAMPLES_FILE, now: datetime | None = None) -> list[dict]:
    now = now or datetime.now(timezone.utc)
    items = json.loads(Path(path).read_text(encoding="utf-8"))
    emails = []
    for item in items:
        body = _fill_dates(item["body"], now)
        emails.append(
            {
                "gmail_id": f"sample-{item['id']}",
                "thread_id": f"sample-thread-{item['id']}",
                "sender": item["from"],
                "subject": _fill_dates(item["subject"], now),
                "received_at": now - timedelta(days=item["days_ago"]),
                "snippet": body[:150],
                "body": body,
                "labels": ["SAMPLE"],
            }
        )
    return emails