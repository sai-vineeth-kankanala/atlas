from datetime import date, datetime, timezone
from types import SimpleNamespace

import pytest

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

class ConversationModel(FakeToolModel):
    """Answers the 'understand the follow-up' call with JSON, then behaves like FakeToolModel."""

    def __init__(self, understood):
        super().__init__()
        self.understood = understood

    def __call__(self, url, json=None, timeout=None):
        if json.get("format") == "json":
            self.requests.append(json)
            content = __import__("json").dumps(self.understood)
            return SimpleNamespace(raise_for_status=lambda: None,
                                   json=lambda: {"message": {"role": "assistant", "content": content}})
        return super().__call__(url, json=json, timeout=timeout)


HISTORY = [{"role": "user", "content": "What's due this week?"},
           {"role": "assistant", "content": "Your car loan."},
           {"role": "tool", "content": "should be dropped"}]


def test_follow_up_is_rewritten_then_looked_up_without_the_chat_history(session):
    add_bill(session)
    model = ConversationModel({"small_talk": False, "question": "How much is the car loan payment?"})
    steps = []
    answer = Assistant("m", post=model).ask("How much is it?", session, today=TODAY, on_step=steps.append,
                                            history=HISTORY, spoken=True)
    assert answer == "Your car loan of $420.00 is due Dec 30."
    assert "Understood as: How much is the car loan payment?" in steps
    understand_call, lookup_call = model.requests[0], model.requests[1]
    assert "Your car loan." in understand_call["messages"][1]["content"]       # it saw the conversation
    assert "should be dropped" not in understand_call["messages"][1]["content"]
    assert [m["role"] for m in lookup_call["messages"][:2]] == ["system", "user"]  # lookup: no history
    assert lookup_call["messages"][1]["content"] == "How much is the car loan payment?"
    assert "talking out loud" in lookup_call["messages"][0]["content"]


def test_small_talk_in_a_conversation_gets_a_direct_reply(session):
    model = ConversationModel({"small_talk": True, "question": "", "reply": "You're welcome!"})
    assert Assistant("m", post=model).ask("Thanks!", session, today=TODAY, history=HISTORY) == "You're welcome!"
    assert len(model.requests) == 1  # no lookup needed


class AnswersFromMemoryFirst:
    """Answers without a tool the first time (making something up), then behaves once reminded."""

    def __init__(self):
        self.requests = []

    def __call__(self, url, json=None, timeout=None):
        self.requests.append([dict(m) for m in json["messages"]])
        messages = json["messages"]
        if any(m["role"] == "tool" for m in messages):
            message = {"role": "assistant", "content": "Your car loan of $420.00 is due Dec 30."}
        elif "Call the tool" in messages[-1]["content"]:
            message = {"role": "assistant", "content": "",
                       "tool_calls": [{"function": {"name": "upcoming_deadlines", "arguments": {"days": 7}}}]}
        else:
            message = {"role": "assistant", "content": "A subscription is due tomorrow."}  # made up
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: {"message": message})


def test_answer_without_looking_anything_up_is_double_checked_with_the_tools(session):
    add_bill(session)
    steps = []
    answer = Assistant("m", post=AnswersFromMemoryFirst()).ask(
        "And what's due after that?", session, today=TODAY, on_step=steps.append,
        history=[{"role": "user", "content": "When is my interview?"},
                 {"role": "assistant", "content": "Monday."}])
    assert answer == "Your car loan of $420.00 is due Dec 30."
    assert "Double-checking with the tools..." in steps
    assert any(s.startswith("Using tool: upcoming_deadlines") for s in steps)


def test_small_talk_is_still_answered_if_no_tool_fits(session):
    class SmallTalk:
        def __call__(self, url, json=None, timeout=None):
            return SimpleNamespace(raise_for_status=lambda: None,
                                   json=lambda: {"message": {"role": "assistant", "content": "You're welcome!"}})

    assert Assistant("m", post=SmallTalk()).ask("Thanks!", session, today=TODAY) == "You're welcome!"


@pytest.mark.parametrize("args", [{"days": "a week"}, {"days": 10**12}, "not json", "[7]", {"nonsense": 1}])
def test_unusable_tool_arguments_fall_back_to_the_defaults(session, args):
    add_bill(session)
    fake = FakeToolModel(args=args)
    answer = Assistant("m", post=fake).ask("What's due?", session, today=TODAY)
    assert "$420.00" in answer
    assert "420.0" in next(m for m in fake.requests[1]["messages"] if m["role"] == "tool")["content"]
