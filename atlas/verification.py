"""Double-checks the AI's answer with plain code, so we know how much to trust it.

trust = "verified"  every check passed and the AI is very confident
        "check"     looks right, but please confirm
        "review"    something didn't check out; Atlas won't act on it until you confirm
"""
import re
from datetime import date, datetime


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def _quote_in_body(quote: str | None, body: str) -> bool:
    return bool(quote) and _normalize(quote) in _normalize(body)


def _amount_in_text(amount: float, text: str) -> bool:
    plain = text.replace(",", "")
    candidates = {f"{amount:.2f}", f"{amount:g}"}
    if float(amount).is_integer():
        candidates.add(str(int(amount)))
    return any(re.search(rf"(?<![\d.]){re.escape(c)}(?![\d])", plain) for c in candidates)


def parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def verify(analysis: dict, body: str) -> tuple[str, list[str]]:
    """Return (trust, notes). Notes explain every failed check in plain English."""
    notes: list[str] = []
    evidence = analysis.get("evidence") or {}
    text = body or ""

    if analysis.get("amount") is not None:
        quote = evidence.get("amount")
        if not _quote_in_body(quote, text):
            notes.append("Amount: the quoted text was not found in the email.")
        elif not _amount_in_text(float(analysis["amount"]), quote):
            notes.append("Amount: the number does not match the quoted text.")

    if analysis.get("due_date") is not None:
        if parse_date(analysis["due_date"]) is None:
            notes.append("Due date is not a valid date.")
        if not _quote_in_body(evidence.get("due_date"), text):
            notes.append("Due date: the quoted text was not found in the email.")

    if analysis.get("event_at") is not None:
        if parse_datetime(analysis["event_at"]) is None:
            notes.append("Event time is not a valid date/time.")
        if not _quote_in_body(evidence.get("event_at"), text):
            notes.append("Event time: the quoted text was not found in the email.")

    confidence = float(analysis.get("confidence", 0))
    if notes or confidence < 0.7:
        if confidence < 0.7:
            notes.append(f"Low confidence ({confidence:.0%}).")
        return "review", notes
    if confidence < 0.9:
        return "check", notes
    return "verified", notes