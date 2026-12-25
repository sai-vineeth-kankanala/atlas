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