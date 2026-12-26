"""Double-checks the AI's answer with plain code, so we know how much to trust it.

trust = "verified"  every check passed and the AI is very confident
        "check"     looks right, but please confirm
        "review"    something didn't check out; Atlas won't act on it until you confirm
"""
import re
from datetime import date, datetime
from difflib import SequenceMatcher

REWORDED_QUOTE_MIN_SIMILARITY = 0.75  # how close a reworded quote must be to the email's real sentence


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


def _sentences_mentioning(day: date, body: str) -> list[str]:
    """Sentences of the email that contain this date, written any of the usual ways."""
    month, mon, d, y = day.strftime("%B"), day.strftime("%b"), day.day, day.year
    patterns = [
        rf"{month}\s+0?{d}(?!\d)", rf"{mon}\.?\s+0?{d}(?!\d)", rf"0?{d}\s+{month}",
        rf"{day.isoformat()}", rf"0?{day.month}/0?{d}/{y}",
    ]
    date_re = re.compile(rf"(?<!\w)(?:{'|'.join(patterns)})", re.IGNORECASE)
    sentences = re.split(r"(?<=[.!?])\s+|\n+", body)
    return [s.strip() for s in sentences if date_re.search(s)]


def _check_date_evidence(field: str, label: str, day: date | None, evidence: dict, text: str,
                         notes: list[str]) -> None:
    """The quote must be in the email. If the AI slightly reworded it, accept it only when the email has a
    sentence with that same date that reads almost the same, and swap in the email's real sentence."""
    quote = evidence.get(field)
    if _quote_in_body(quote, text):
        return
    if day and quote:
        for sentence in _sentences_mentioning(day, text):
            if SequenceMatcher(None, _normalize(quote).strip(" ."),
                               _normalize(sentence).strip(" .")).ratio() >= REWORDED_QUOTE_MIN_SIMILARITY:
                evidence[field] = sentence  # the email's own words, so the proof highlight is real text
                return
    notes.append(f"{label}: the quoted text was not found in the email.")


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
    evidence = analysis.get("evidence")
    if not isinstance(evidence, dict):
        evidence = analysis["evidence"] = {}
    text = body or ""

    if analysis.get("amount") is not None:
        quote = evidence.get("amount")
        if not _quote_in_body(quote, text):
            notes.append("Amount: the quoted text was not found in the email.")
        elif not _amount_in_text(float(analysis["amount"]), quote):
            notes.append("Amount: the number does not match the quoted text.")

    if analysis.get("due_date") is not None:
        due = parse_date(analysis["due_date"])
        if due is None:
            notes.append("Due date is not a valid date.")
        _check_date_evidence("due_date", "Due date", due, evidence, text, notes)

    if analysis.get("event_at") is not None:
        event = parse_datetime(analysis["event_at"])
        if event is None:
            notes.append("Event time is not a valid date/time.")
        _check_date_evidence("event_at", "Event time", event.date() if event else None, evidence, text, notes)

    confidence = float(analysis.get("confidence", 0))
    if notes or confidence < 0.7:
        if confidence < 0.7:
            notes.append(f"Low confidence ({confidence:.0%}).")
        return "review", notes
    if confidence < 0.9:
        return "check", notes
    return "verified", notes