from datetime import date, datetime, timezone
from types import SimpleNamespace

from atlas.assistant import MAX_STEPS, TOOL_SPECS, Assistant
from atlas.insights import save_insight
from atlas.models import Email

TODAY = date(2026, 12, 25)


class FakeToolModel:
    """First reply asks for a tool, second reply answers using the tool result."""

    def __init__(self, tool_name="upcoming_deadlines", args=None, loop_forever=False):
        self.tool_name, self.args, self.loop_forever = tool_name, args or {"days": 7}, loop_forever
        self.requests = []

    def __call__(self, url, json=None, timeout=None):
        self.requests.append(json)
        has_tool_result = any(m["role"] == "tool" for m in json["messages"])
        if has_tool_result and not self.loop_forever:
            message = {"role": "assistant", "content": "Your car loan of $420.00 is due Dec 30."}
        else:
            message = {"role": "assistant", "content": "",
                       "tool_calls": [{"function": {"name": self.tool_name, "arguments": self.args}}]}
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: {"message": message})


def add_bill(session):
    email = Email(gmail_id="bill", thread_id="t", sender="x@example.com", subject="s", snippet="",
                  body="Pay $420.00 by December 30", labels=[], source="sample",
                  received_at=datetime(2026, 12, 24, tzinfo=timezone.utc))
    session.add(email)
    session.flush()
    save_insight(session, email, {"category": "bill", "confidence": 0.95, "summary": "Car loan",
                                  "amount": 420.0, "due_date": "2026-12-30", "action_needed": True,
                                  "evidence": {"amount": "$420.00", "due_date": "December 30"}}, "m")


def test_assistant_calls_a_tool_then_answers_and_reports_steps(session):
    add_bill(session)
    fake = FakeToolModel()
    steps = []
    answer = Assistant("m", post=fake).ask("What's due this week?", session, today=TODAY, on_step=steps.append)

    assert "$420.00" in answer
    tool_message = next(m for m in fake.requests[1]["messages"] if m["role"] == "tool")
    assert "420.0" in tool_message["content"]          # the real data was given to the model
    assert any("upcoming_deadlines" in s for s in steps)  # the live feed saw the tool call
    assert "Today is Friday, December 25, 2026" in fake.requests[0]["messages"][0]["content"]


def test_only_read_only_tools_exist():
    names = {t["function"]["name"] for t in TOOL_SPECS}
    assert names == {"upcoming_deadlines", "reminders", "job_applications", "stale_applications", "search_emails"}
    assert not any(word in n for n in names for word in ("send", "pay", "delete", "update"))


def test_unknown_tool_and_endless_loops_are_handled(session):
    fake = FakeToolModel(tool_name="pay_bill", loop_forever=True)
    answer = Assistant("m", post=fake).ask("Pay my rent", session, today=TODAY)
    assert "couldn't finish" in answer
    assert len(fake.requests) == MAX_STEPS


def test_open_filter_includes_every_in_progress_stage(session):
    from atlas.assistant import tool_job_applications
    from tests.test_job_tracker import add
    from atlas.job_tracker import rebuild_job_tracker

    add(session, "a", 5, "careers@contoso.example", "job_application", "Contoso")
    add(session, "b", 3, "x@fabrikam.example", "interview", "Fabrikam")
    add(session, "c", 2, "x@tailspin.example", "rejection", "Tailspin")
    rebuild_job_tracker(session)
    names = {j["company"] for j in tool_job_applications(session, TODAY, status="open")}
    assert names == {"Contoso", "Fabrikam"}