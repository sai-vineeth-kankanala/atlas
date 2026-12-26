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
    calls: list = []

    def ask(self, question, session, today=None, on_step=None, history=None, spoken=False):
        FakeAssistant.calls.append({"question": question, "history": history, "spoken": spoken})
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

def test_live_conversation_remembers_earlier_turns_until_reset(client):
    FakeAssistant.calls.clear()

    def ask(ws, question, voice=True):
        ws.send_json({"question": question, "voice": voice})
        while (msg := ws.receive_json())["type"] == "step":
            pass
        return msg

    with client.websocket_connect("/ws/ask") as ws:
        ask(ws, "When is my next interview?")
        ask(ws, "And the one after that?")
        ws.send_json({"type": "reset"})
        ask(ws, "New topic", voice=False)

    first, second, third = FakeAssistant.calls
    assert first["history"] == [] and first["spoken"] is True
    assert [m["content"] for m in second["history"]] == [
        "When is my next interview?", "You asked: When is my next interview?"]
    assert third["history"] == [] and third["spoken"] is False


def test_requests_for_another_host_name_are_refused(client):
    assert client.get("/dashboard", headers={"Host": "evil.example"}).status_code == 400
    assert client.get("/dashboard", headers={"Host": "localhost:8000"}).status_code == 200


def test_live_ask_survives_malformed_messages(client):
    with client.websocket_connect("/ws/ask") as ws:
        for bad in ("not json", "[1, 2]"):
            ws.send_text(bad)
            assert ws.receive_json()["type"] == "error"
        ws.send_json({"question": "Still there?"})
        while (msg := ws.receive_json())["type"] == "step":
            pass
        assert msg == {"type": "answer", "text": "You asked: Still there?"}
