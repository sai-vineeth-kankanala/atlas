"""Measures how accurate the AI is on the sample emails, whose correct answers we know."""
import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from atlas.samples import load_samples
from atlas.verification import parse_date, parse_datetime, verify

EXPECTED_FILE = Path(__file__).resolve().parent.parent / "samples" / "expected.json"


@dataclass
class Score:
    correct: int = 0
    total: int = 0

    def add(self, ok: bool) -> None:
        self.total += 1
        self.correct += int(ok)

    def __str__(self) -> str:
        if self.total == 0:
            return "n/a"
        return f"{self.correct}/{self.total} ({self.correct / self.total:.0%})"


@dataclass
class EvalReport:
    category: Score = field(default_factory=Score)
    amount: Score = field(default_factory=Score)
    due_date: Score = field(default_factory=Score)
    event_date: Score = field(default_factory=Score)
    trust_counts: dict = field(default_factory=dict)
    rows: list = field(default_factory=list)  # (sample id, expected, got, ok)


def evaluate(analyzer, now: datetime | None = None,
             expected_file: Path = EXPECTED_FILE) -> EvalReport:
    now = now or datetime.now(timezone.utc)
    expected = json.loads(Path(expected_file).read_text(encoding="utf-8"))
    report = EvalReport()

    for sample in load_samples(now=now):
        sid = sample["gmail_id"].removeprefix("sample-")
        exp = expected.get(sid)
        if exp is None:
            continue
        got = analyzer.analyze(sample["sender"], sample["subject"], sample["body"], sample["received_at"])
        trust, _ = verify(got, sample["body"])
        report.trust_counts[trust] = report.trust_counts.get(trust, 0) + 1

        cat_ok = got.get("category") in exp["category"]
        report.category.add(cat_ok)
        if "amount" in exp:
            report.amount.add(got.get("amount") is not None
                              and any(abs(float(got["amount"]) - a) < 0.01 for a in exp["amount"]))
        if "due_in_days" in exp:
            want = (now + timedelta(days=exp["due_in_days"])).date()
            report.due_date.add(parse_date(got.get("due_date")) == want)
        if "event_in_days" in exp:
            want = (now + timedelta(days=exp["event_in_days"])).date()
            event = parse_datetime(got.get("event_at"))
            report.event_date.add(event is not None and event.date() == want)

        report.rows.append((sid, "/".join(exp["category"]), got.get("category"), cat_ok))
    return report