"""Phase 5 tests: PII guard and templates."""
import pytest

from src.config import ALLOWED_URLS
from src.generation import templates
from src.generation.guards import check_pii

PII = [
    ("My PAN is ABCDE1234F", "pan"),
    ("pan abcde1234f what is exit load", "pan"),
    ("Aadhaar 1234 5678 9012", "aadhaar"),
    ("my aadhaar is 123456789012", "aadhaar"),
    ("aadhaar 1234-5678-9012 please", "aadhaar"),
    ("call me on 9876543210", "phone"),
    ("my number is +91 98765 43210", "phone"),
    ("+919876543210", "phone"),
    ("reach me at 98765-43210", "phone"),
    ("email me at john.doe+mf@gmail.com", "email"),
    ("test@example.co.in", "email"),
    ("my OTP is 482913", "otp"),
    ("482913 is my otp", "otp"),
    ("one time password: 7391", "otp"),
    ("account number 123456789012345", "account_number"),
    ("my a/c no is 50100123456789", "account_number"),
    ("acct 00112233445566", "account_number"),
]

CLEAN = [
    "What is the expense ratio of HDFC Mid Cap Fund?",
    "What is the exit load in 2024?",
    "Minimum SIP is Rs 500 for ELSS?",
    "What is the lock-in period of 3 years for ELSS?",
    "Tax above Rs 1.25 lakh is taxed at 12.5%",
    "AUM of 100687 crore for mid cap",
    "How do I download my capital-gains statement?",
    "What is an OTP?",
    "Who is the CEO of HDFC Mutual Fund?",
    "Launch date 01-Jan-2013 for mid cap?",
    "Fund size 1,00,687.07 Cr",
    "HDFC Flexi Cap since 1995",
]


@pytest.mark.parametrize("text,kind", PII)
def test_pii_is_blocked(text, kind):
    hit, got = check_pii(text)
    assert hit, text
    assert got == kind


@pytest.mark.parametrize("text", CLEAN)
def test_clean_text_not_blocked(text):
    assert check_pii(text) == (False, None)


def test_guard_never_returns_matched_text():
    _, kind = check_pii("my PAN is ABCDE1234F")
    assert "ABCDE" not in str(kind)


# ---- templates
def test_pii_response_has_no_link():
    r = templates.pii_response()
    assert r["type"] == "pii_blocked" and r["source_url"] is None


def test_refusal_links_to_named_scheme():
    r = templates.refusal_for("advice", "Should I buy HDFC Mid Cap?")
    assert r["type"] == "refusal"
    assert r["source_url"] == "https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth"


def test_refusal_defaults_to_amc_page():
    r = templates.refusal_for("performance", "what are the returns?")
    assert r["source_url"] == "https://groww.in/mutual-funds/amc/hdfc-mutual-funds"


def test_factual_intent_has_no_refusal():
    assert templates.refusal_for("factual", "exit load") is None


@pytest.mark.parametrize("intent", ["advice", "performance", "out_of_scope"])
def test_refusal_urls_are_allow_listed_and_text_has_no_url(intent):
    r = templates.refusal_for(intent, "anything")
    assert r["source_url"] in ALLOWED_URLS
    assert "http" not in r["answer"]


def test_not_found_and_clarify_use_allow_listed_urls():
    assert templates.not_found_response(None)["source_url"] in ALLOWED_URLS
    assert templates.need_scheme_response()["source_url"] in ALLOWED_URLS
