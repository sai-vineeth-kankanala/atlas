"""Command-line tools.

  python -m atlas.cli sync --days 30   # copy the last 30 days of Gmail into the database
  python -m atlas.cli load-samples     # load synthetic sample emails instead (demo/testing)
  python -m atlas.cli stats            # show how many emails are stored and the latest ones
"""
import argparse
import logging

from atlas.config import settings
from atlas.db import create_session_factory
from atlas.repository import count_emails, existing_gmail_ids, recent_emails, save_email
from atlas.samples import load_samples

log = logging.getLogger("atlas")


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


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(prog="atlas")
    sub = parser.add_subparsers(dest="command", required=True)
    sync = sub.add_parser("sync", help="Copy recent Gmail emails into the database")
    sync.add_argument("--days", type=int, default=30)
    sub.add_parser("load-samples", help="Load synthetic sample emails")
    sub.add_parser("stats", help="Show stored email count and latest emails")
    args = parser.parse_args()

    if args.command == "sync":
        cmd_sync(args.days)
    elif args.command == "load-samples":
        cmd_load_samples()
    else:
        cmd_stats()


if __name__ == "__main__":
    main()