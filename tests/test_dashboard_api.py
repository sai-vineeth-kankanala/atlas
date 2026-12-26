import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from atlas import api
from atlas.db import create_session_factory
from atlas.insights import save_insight
from atlas.job_tracker import rebuild_job_tracker
from atlas.models import Email
from tests.test_job_tracker import NOW, add


class FakeAssistant:
    def ask(self, question, session, today=None, on_step=None):
        on_step("Thinking about your question...")
        on_step("Using tool: job_applications")
        on_step("Answer ready.")
        return f"You asked: {question}"


@pytest.fixture
def client(tmp_path):
    # A file database, because the test client runs requests in another thread.
    factory = create_session_factory(f"sqlite:///{tmp_path / 'test.db'}")
    with factory() as s:
        add(s, "a", 9, "careers@fabrikam.example", "job_application", "Fabrikam", "Backend Engineer")
        add(s, "b", 2, "priya@fabrikam.example", "interview", "Fabrikam")
        add(s, "c", 1, "hr@adventure.example", "offer", "Adventure Works", "Software Engineer")
        add(s, "d", 5, "careers@tailspin.example", "rejection", "Tailspin")
        bill = Email(gmail_id="bill", thread_id="t", sender="billing@power.example", subject="Your bill",
                     snippet="", body="Amount due: $84.20. Please pay by the due date.", labels=[],
                     received_at=NOW, source="sample")
        s.add(bill)
        s.flush()
        save_insight(s, bill, {"category": "bill", "confidence": 0.9, "summary": "Power bill",
                               "amount": 84.2, "currency": "USD", "action_needed": True,
                               "evidence": {"amount": "Amount due: $84.20"}}, "m")
        rebuild_job_tracker(s)
        s.commit()
        bill_id = bill.id

    api.app.dependency_overrides[api.get_session_factory] = lambda: factory
    api.app.dependency_overrides[api.get_assistant_factory] = lambda: FakeAssistant
    c = TestClient(api.app)
    c.bill_id = bill_id
    yield c
    api.app.dependency_overrides.clear()


def test_dashboard_splits_open_jobs_offers_and_closed(client):
    data = client.get("/dashboard").json()
    assert [j["company"] for j in data["open_jobs"]] == ["Fabrikam"]
    assert [j["company"] for j in data["offers"]] == ["Adventure Works"]
    assert [j["company"] for j in data["closed_jobs"]] == ["Tailspin"]
    assert data["stats"]["emails"] == 5
    assert set(data) >= {"today", "reminders", "upcoming", "stats"}


def test_proof_returns_body_and_evidence(client):
    proof = client.get(f"/emails/{client.bill_id}/proof").json()
    assert proof["evidence"]["amount"] in proof["body"]
    assert client.get("/emails/99999/proof").status_code == 404


def test_cors_allows_only_the_dashboard(client):
    ok = client.get("/health", headers={"Origin": "http://localhost:4200"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:4200"
    bad = client.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in bad.headers


def test_live_ask_streams_steps_then_answer(client):
    with client.websocket_connect("/ws/ask") as ws:
        ws.send_json({"question": "Which applications are open?"})
        messages = []
        while True:
            msg = ws.receive_json()
            messages.append(msg)
            if msg["type"] in ("answer", "error"):
                break
    assert [m["text"] for m in messages if m["type"] == "step"] == [
        "Thinking about your question...", "Using tool: job_applications", "Answer ready."]
    assert messages[-1] == {"type": "answer", "text": "You asked: Which applications are open?"}


def test_live_ask_refuses_other_websites(client):
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws/ask", headers={"Origin": "https://evil.example"}) as ws:
            ws.receive_json()