from atlas.verification import verify

BODY = "Your car loan payment of $420.00 is due on December 30, 2026.\nThanks."


def analysis(**overrides):
    base = {
        "category": "bill",
        "confidence": 0.97,
        "summary": "Car loan payment due.",
        "amount": 420.0,
        "due_date": "2026-12-30",
        "action_needed": True,
        "evidence": {"amount": "$420.00", "due_date": "December 30, 2026"},
    }
    base.update(overrides)
    return base


def test_correct_answer_is_verified():
    assert verify(analysis(), BODY) == ("verified", [])


def test_medium_confidence_needs_a_check():
    trust, _ = verify(analysis(confidence=0.8), BODY)
    assert trust == "check"


def test_amount_that_does_not_match_quote_goes_to_review():
    trust, notes = verify(analysis(amount=240.0), BODY)
    assert trust == "review"
    assert any("Amount" in n for n in notes)


def test_made_up_quote_goes_to_review():
    trust, notes = verify(analysis(evidence={"amount": "$420.00", "due_date": "January 5, 2027"}), BODY)
    assert trust == "review"
    assert any("Due date" in n for n in notes)


def test_invalid_date_goes_to_review():
    trust, _ = verify(analysis(due_date="2026-13-45"), BODY)
    assert trust == "review"


def test_low_confidence_goes_to_review():
    trust, notes = verify(analysis(confidence=0.5), BODY)
    assert trust == "review"
    assert any("Low confidence" in n for n in notes)


def test_email_with_no_amounts_or_dates_is_fine():
    result = verify({"category": "newsletter", "confidence": 0.95, "summary": "News.",
                     "action_needed": False, "evidence": {}}, "Weekly news")
    assert result == ("verified", [])


def test_slightly_reworded_date_quote_is_accepted_and_replaced_with_the_real_sentence():
    body = "Your rent of $1,350.00 is due on January 02, 2027. A late fee of $75 applies after January 05, 2027."
    analysis = {"category": "bill", "confidence": 0.95, "amount": 1350.0, "due_date": "2027-01-02",
                "evidence": {"amount": "$1,350.00", "due_date": "Your rent is due on January 02, 2027."}}
    trust, notes = verify(analysis, body)
    assert trust == "verified", notes
    assert analysis["evidence"]["due_date"] == "Your rent of $1,350.00 is due on January 02, 2027."


def test_wrong_date_with_a_reworded_quote_still_goes_to_review():
    # The late-fee date is in the email, but it is not the due date: Atlas must not accept it.
    body = "Your rent of $1,350.00 is due on January 02, 2027. A late fee of $75 applies after January 05, 2027."
    analysis = {"category": "bill", "confidence": 0.95, "due_date": "2027-01-05",
                "evidence": {"due_date": "Rent is due January 05, 2027"}}
    trust, notes = verify(analysis, body)
    assert trust == "review"
    assert any("Due date" in n for n in notes)


def test_january_2_does_not_match_january_20():
    analysis = {"category": "bill", "confidence": 0.95, "due_date": "2027-01-02",
                "evidence": {"due_date": "Payment due January 2, 2027."}}
    assert verify(analysis, "Payment due January 20, 2027.")[0] == "review"


def test_reverify_upgrades_stored_results_after_a_rule_change(session):
    from datetime import datetime, timezone

    from atlas.insights import reverify_all
    from atlas.models import Email, EmailInsight

    email = Email(gmail_id="rent", thread_id="t", sender="rent@oakridge.example", subject="Rent", snippet="",
                  body="Your rent of $1,350.00 is due on January 02, 2027.", labels=[],
                  received_at=datetime(2026, 12, 22, tzinfo=timezone.utc), source="sample")
    session.add(email)
    session.flush()
    session.add(EmailInsight(email_id=email.id, category="bill", confidence=0.95, summary="Rent",
                             amount=1350.0, currency="USD", due_date=datetime(2027, 1, 2).date(),
                             evidence={"amount": "$1,350.00", "due_date": "Your rent is due on January 02, 2027."},
                             trust="review", trust_notes=["old rule"], model="m"))
    session.flush()

    assert reverify_all(session) == 1
    insight = session.query(EmailInsight).one()
    assert insight.trust == "verified"
    assert insight.trust_notes == []
