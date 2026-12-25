from datetime import datetime, timedelta, timezone

from atlas.insights import save_insight
from atlas.job_tracker import company_key, list_jobs, rebuild_job_tracker, stale_applications
from atlas.models import Email

NOW = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)


def add(session, gid, days_ago, sender, category, company=None, role=None):
    email = Email(gmail_id=gid, thread_id="t", sender=sender, subject="s", snippet="", body="b",
                  labels=[], received_at=NOW - timedelta(days=days_ago), source="sample")
    session.add(email)
    session.flush()
    save_insight(session, email, {"category": category, "confidence": 0.95, "summary": f"{category} email",
                                  "company": company, "role": role, "action_needed": False, "evidence": {}}, "m")


def test_company_names_are_normalized():
    assert company_key("Fabrikam, Inc.", None) == "fabrikam"
    assert company_key("Fabrikam Careers", None) == "fabrikam"
    assert company_key(None, "Hiring <careers@fabrikam.example>") == "fabrikam"
    assert company_key(None, None) is None


def test_status_follows_the_latest_email_and_keeps_the_timeline(session):
    add(session, "a", 9, "careers@fabrikam.example", "job_application", "Fabrikam", "Backend Engineer")
    add(session, "b", 2, "priya@fabrikam.example", "interview", "Fabrikam Inc")
    add(session, "c", 7, "careers@tailspin.example", "rejection", "Tailspin")
    add(session, "d", 1, "news@techdigest.example", "newsletter")  # not a job email: ignored

    assert rebuild_job_tracker(session) == 2
    jobs = {j.company_key: j for j in list_jobs(session)}
    assert jobs["fabrikam"].status == "interview"
    assert jobs["fabrikam"].role == "Backend Engineer"
    assert [t["status"] for t in jobs["fabrikam"].timeline] == ["applied", "interview"]
    assert jobs["tailspin"].status == "rejected"


def test_rebuild_is_safe_to_run_twice(session):
    add(session, "a", 3, "careers@contoso.example", "job_application", "Contoso")
    rebuild_job_tracker(session)
    rebuild_job_tracker(session)
    assert len(list_jobs(session)) == 1


def test_stale_applications_need_a_follow_up(session):
    add(session, "a", 20, "careers@contoso.example", "job_application", "Contoso")
    add(session, "b", 2, "careers@northwind.example", "job_application", "Northwind")
    rebuild_job_tracker(session)
    assert [j.company for j in stale_applications(session, days=14, now=NOW)] == ["Contoso"]