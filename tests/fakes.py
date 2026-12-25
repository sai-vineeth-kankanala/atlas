"""A fake local AI server, so tests never need Ollama running."""
import json
from types import SimpleNamespace


class FakeOllama:
    """Pretends to be Ollama's /api/chat endpoint. answer_for(email_text) -> dict."""

    def __init__(self, answer_for, raw: str | None = None):
        self._answer_for = answer_for
        self._raw = raw  # set to send back broken output on purpose
        self.calls = []

    def __call__(self, url, json=None, timeout=None):  # same signature as httpx.post
        self.calls.append({"url": url, "json": json})
        email_text = json["messages"][-1]["content"]
        content = self._raw if self._raw is not None else _dumps(self._answer_for(email_text))
        return SimpleNamespace(raise_for_status=lambda: None,
                               json=lambda: {"message": {"content": content}})


def _dumps(data):
    return json.dumps(data)