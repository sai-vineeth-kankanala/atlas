import base64

from atlas.email_parser import extract_body, html_to_text, parse_message


def b64(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode()).decode().rstrip("=")


def gmail_message(parts: list[dict]) -> dict:
    return {
        "id": "abc123",
        "threadId": "t1",
        "internalDate": "1767225600000",  # 2026-01-01 00:00:00 UTC
        "snippet": "Your payment &amp; statement",
        "labelIds": ["INBOX"],
        "payload": {
            "mimeType": "multipart/alternative",
            "headers": [
                {"name": "From", "value": "Bank <bank@example.com>"},
                {"name": "Subject", "value": "Payment due"},
            ],
            "parts": parts,
        },
    }


def test_parse_message_reads_headers_date_and_prefers_plain_text():
    msg = gmail_message([
        {"mimeType": "text/plain", "body": {"data": b64("Pay $420 by Jan 5")}},
        {"mimeType": "text/html", "body": {"data": b64("<p>HTML version</p>")}},
    ])
    data = parse_message(msg)
    assert data["gmail_id"] == "abc123"
    assert data["sender"] == "Bank <bank@example.com>"
    assert data["subject"] == "Payment due"
    assert data["received_at"].year == 2026 and data["received_at"].tzinfo is not None
    assert data["snippet"] == "Your payment & statement"
    assert data["body"] == "Pay $420 by Jan 5"


def test_html_is_converted_when_there_is_no_plain_text():
    payload = {"mimeType": "text/html", "body": {"data": b64("<style>x{}</style><p>Due&nbsp;Friday</p><br>Thanks")}}
    text = extract_body(payload)
    assert "Due" in text and "Friday" in text and "Thanks" in text and "<" not in text


def test_nested_parts_are_found():
    msg = gmail_message([
        {"mimeType": "multipart/alternative", "parts": [
            {"mimeType": "text/plain", "body": {"data": b64("Nested body")}},
        ]},
    ])
    assert parse_message(msg)["body"] == "Nested body"


def test_html_to_text_removes_scripts():
    assert "alert" not in html_to_text("<script>alert(1)</script><b>Hello</b>")