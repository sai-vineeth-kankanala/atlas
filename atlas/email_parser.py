"""Turns a raw Gmail API message into simple fields."""
import base64
import html
import re
from datetime import datetime, timezone


def get_header(headers: list[dict], name: str) -> str | None:
    for h in headers:
        if h.get("name", "").lower() == name.lower():
            return h.get("value")
    return None


def decode_b64url(data: str) -> str:
    padded = data + "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(padded).decode("utf-8", errors="replace")


def html_to_text(raw: str) -> str:
    text = re.sub(r"(?is)<(script|style).*?</\1>", " ", raw)
    text = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>", "\n", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()


def _walk(part: dict, plain: list[str], htmls: list[str]) -> None:
    mime = part.get("mimeType", "")
    data = (part.get("body") or {}).get("data")
    if data:
        if mime == "text/plain":
            plain.append(decode_b64url(data))
        elif mime == "text/html":
            htmls.append(decode_b64url(data))
    for child in part.get("parts") or []:
        _walk(child, plain, htmls)


def extract_body(payload: dict) -> str:
    """Prefer the plain-text version of an email; fall back to HTML converted to text."""
    plain: list[str] = []
    htmls: list[str] = []
    _walk(payload, plain, htmls)
    if plain:
        return "\n".join(plain).strip()
    if htmls:
        return html_to_text("\n".join(htmls))
    return ""


def parse_message(msg: dict) -> dict:
    payload = msg.get("payload", {})
    headers = payload.get("headers", [])
    return {
        "gmail_id": msg["id"],
        "thread_id": msg.get("threadId"),
        "sender": get_header(headers, "From"),
        "subject": get_header(headers, "Subject"),
        "received_at": datetime.fromtimestamp(int(msg["internalDate"]) / 1000, tz=timezone.utc),
        "snippet": html.unescape(msg.get("snippet", "")),
        "body": extract_body(payload),
        "labels": msg.get("labelIds", []),
    }