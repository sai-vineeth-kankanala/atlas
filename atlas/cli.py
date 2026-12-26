"""Command-line tools.

  python -m atlas.cli sync --days 30     # copy the last 30 days of Gmail into the database
  python -m atlas.cli load-samples       # load synthetic sample emails instead (demo/testing)
  python -m atlas.cli stats              # show how many emails are stored and the latest ones
  python -m atlas.cli analyze --limit 20 # AI reads new emails and saves what it found
  python -m atlas.cli insights           # show what the AI found
  python -m atlas.cli upcoming --days 14 # bills and deadlines coming up
  python -m atlas.cli eval               # measure AI accuracy on the sample emails
  python -m atlas.cli jobs               # job tracker: every company and its status
  python -m atlas.cli reminders          # what's coming up in the next 7 days
  python -m atlas.cli ask "What's due this week?"   # ask Atlas anything
"""
import argparse
import logging

from atlas.config import settings
from atlas.db import create_session_factory
from atlas.repository import count_emails, existing_gmail_ids, recent_emails, save_email
from atlas.samples import load_samples

log = logging.getLogger("atlas")
TRUST_ICON = {"verified": "[OK]   ", "check": "[CHECK]", "review": "[REVIEW]"}


def cmd_sync(days: int) -> None:
    # Imported here so tests and sample mode don't need Google libraries configured.
    from atlas.crypto import TokenStore
    from atlas.email_parser import parse_message
    from atlas.gmail_client import GmailClient, get_credentials

    Session = create_session_factory()
    store = TokenStore(settings.token_file, settings.token_encryption_key)
    client = GmailClient(get_credentials(store, settings.google_credentials_file))

    ids = client.list_message_ids(days)
    log.info("Found %d emails from the last %d days", len(ids), days)

    with Session() as session:
        known = existing_gmail_ids(session, ids)
        new_ids = [i for i in ids if i not in known]
        saved = 0
        for n, message_id in enumerate(new_ids, start=1):
            try:
                data = parse_message(client.get_message(message_id))
            except Exception as exc:  # one bad email must not stop the whole sync
                log.warning("Skipped email %s (%s)", message_id, type(exc).__name__)
                continue
            if save_email(session, data):
                saved += 1
            if n % 50 == 0:
                session.commit()
                log.info("Progress: %d/%d", n, len(new_ids))
        session.commit()

    log.info("Done: %d new emails saved, %d were already stored", saved, len(known))


def cmd_load_samples() -> None:
    Session = create_session_factory()
    with Session() as session:
        saved = sum(save_email(session, e, source="sample") for e in load_samples())
        session.commit()
    log.info("Loaded %d sample emails", saved)


def cmd_stats() -> None:
    Session = create_session_factory()
    with Session() as session:
        print(f"Emails stored: {count_emails(session)}\n")
        for e in recent_emails(session, limit=10):
            print(f"{e.received_at:%Y-%m-%d}  {(e.sender or '')[:30]:<30}  {e.subject or '(no subject)'}")


def cmd_analyze(limit: int) -> None:
    from atlas.ai_analyzer import create_analyzer
    from atlas.insights import save_insight, unprocessed_emails

    analyzer = create_analyzer()
    Session = create_session_factory()
    with Session() as session:
        emails = unprocessed_emails(session, limit)
        log.info("Analyzing %d new emails with %s", len(emails), analyzer.model)
        done = 0
        for email in emails:
            try:
                analysis = analyzer.analyze(email.sender, email.subject, email.body, email.received_at)
                insight = save_insight(session, email, analysis, analyzer.model)
                session.commit()
                done += 1
                log.info("Email %d -> %s (%s)", email.id, insight.category, insight.trust)
            except Exception as exc:  # one failure must not stop the rest; never log email content
                session.rollback()
                log.warning("Could not analyze email %d (%s)", email.id, type(exc).__name__)
        from atlas.job_tracker import rebuild_job_tracker

        companies = rebuild_job_tracker(session)
        session.commit()
    log.info("Done: %d emails analyzed, job tracker updated (%d companies)", done, companies)


def cmd_insights() -> None:
    from atlas.insights import list_insights

    Session = create_session_factory()
    with Session() as session:
        for i in list_insights(session, limit=30):
            extra = ""
            if i.amount is not None:
                extra += f" ${i.amount:,.2f}"
            if i.due_date:
                extra += f" due {i.due_date:%b %d}"
            if i.event_at:
                extra += f" on {i.event_at:%b %d %H:%M}"
            print(f"{TRUST_ICON[i.trust]} {i.category:<15} {i.summary}{extra}")


def cmd_upcoming(days: int) -> None:
    from atlas.insights import upcoming_deadlines

    Session = create_session_factory()
    with Session() as session:
        items = upcoming_deadlines(session, days)
        if not items:
            print(f"Nothing due in the next {days} days.")
        for i in items:
            amount = f"${i.amount:,.2f}" if i.amount is not None else ""
            print(f"{i.due_date:%a %b %d}  {TRUST_ICON[i.trust]} {i.category:<12} {amount:>10}  {i.summary}")


def cmd_eval() -> None:
    from atlas.ai_analyzer import create_analyzer
    from atlas.evaluation import evaluate

    report = evaluate(create_analyzer())
    for sid, want, got, ok in report.rows:
        print(f"{'PASS' if ok else 'FAIL'}  sample {sid}: expected {want:<25} got {got}")
    print(f"\nCategory accuracy : {report.category}")
    print(f"Amount accuracy   : {report.amount}")
    print(f"Due date accuracy : {report.due_date}")
    print(f"Event date accuracy: {report.event_date}")
    print(f"Trust levels      : {report.trust_counts}")


def cmd_jobs() -> None:
    from atlas.job_tracker import list_jobs, rebuild_job_tracker

    Session = create_session_factory()
    with Session() as session:
        rebuild_job_tracker(session)
        session.commit()
        jobs = list_jobs(session)
        if not jobs:
            print("No job emails found yet. Run: python -m atlas.cli analyze")
        for j in jobs:
            steps = " -> ".join(t["status"] for t in j.timeline)
            role = f" ({j.role})" if j.role else ""
            print(f"{j.status.upper():<18} {j.company}{role}\n{'':<18} {steps}  [last update {j.last_update:%b %d}]")


def cmd_reminders(days: int) -> None:
    from atlas.reminders import build_reminders

    Session = create_session_factory()
    with Session() as session:
        items = build_reminders(session, horizon=days)
        if not items:
            print(f"Nothing coming up in the next {days} days.")
        for r in items:
            print(f"{TRUST_ICON[r.trust]} {r.text}")


def cmd_reverify() -> None:
    from atlas.insights import reverify_all

    Session = create_session_factory()
    with Session() as session:
        changed = reverify_all(session)
        session.commit()
    log.info("Re-checked all stored results: %d changed trust level", changed)


def cmd_ask(question: str) -> None:
    from atlas.assistant import create_assistant

    Session = create_session_factory()
    with Session() as session:
        answer = create_assistant().ask(question, session, on_step=lambda text: print(f"  ... {text}"))
    print(f"\nAtlas: {answer}")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # keep request logs quiet
    parser = argparse.ArgumentParser(prog="atlas")
    sub = parser.add_subparsers(dest="command", required=True)
    sync = sub.add_parser("sync", help="Copy recent Gmail emails into the database")
    sync.add_argument("--days", type=int, default=30)
    sub.add_parser("load-samples", help="Load synthetic sample emails")
    sub.add_parser("stats", help="Show stored email count and latest emails")
    analyze = sub.add_parser("analyze", help="AI reads new emails and saves what it found")
    analyze.add_argument("--limit", type=int, default=20)
    sub.add_parser("insights", help="Show what the AI found")
    upcoming = sub.add_parser("upcoming", help="Bills and deadlines coming up")
    upcoming.add_argument("--days", type=int, default=14)
    sub.add_parser("eval", help="Measure AI accuracy on the sample emails")
    sub.add_parser("reverify", help="Re-run the verification rules on stored results (no AI call)")
    sub.add_parser("jobs", help="Job tracker: every company and its status")
    reminders = sub.add_parser("reminders", help="What's coming up soon")
    reminders.add_argument("--days", type=int, default=7)
    ask = sub.add_parser("ask", help="Ask Atlas a question in plain English")
    ask.add_argument("question")
    args = parser.parse_args()

    commands = {
        "sync": lambda: cmd_sync(args.days),
        "load-samples": cmd_load_samples,
        "stats": cmd_stats,
        "analyze": lambda: cmd_analyze(args.limit),
        "insights": cmd_insights,
        "upcoming": lambda: cmd_upcoming(args.days),
        "eval": cmd_eval,
        "reverify": cmd_reverify,
        "jobs": cmd_jobs,
        "reminders": lambda: cmd_reminders(args.days),
        "ask": lambda: cmd_ask(args.question),
    }
    commands[args.command]()


if __name__ == "__main__":
    main()