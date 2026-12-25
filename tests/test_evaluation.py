import json
from datetime import datetime, timezone

from atlas.ai_analyzer import OllamaAnalyzer
from atlas.evaluation import EXPECTED_FILE, evaluate
from tests.fakes import FakeOllama

NOW = datetime(2026, 12, 25, tzinfo=timezone.utc)


def test_eval_scores_right_and_wrong_answers():
    expected = json.loads(EXPECTED_FILE.read_text(encoding="utf-8"))

    def answer(_text):
        # Pretend the AI always says "newsletter": only sample 014 should pass.
        return {"category": "newsletter", "confidence": 0.9, "summary": "x",
                "action_needed": False, "evidence": {}}

    report = evaluate(OllamaAnalyzer("fake", post=FakeOllama(answer)), now=NOW)
    assert report.category.total == len(expected)
    assert report.category.correct == 1
    assert report.amount.correct == 0