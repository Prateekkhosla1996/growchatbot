"""Phase 6 tests: validators and prompt helpers."""
from src.generation import validators as v
from src.generation.llm import strip_think
from src.generation.prompts import build_user_prompt


def test_strip_urls():
    assert v.strip_urls("See https://groww.in/x for details.") == "See for details."
    assert v.strip_urls("Visit www.example.com now") == "Visit now"


def test_sentence_count_basic():
    assert v.count_sentences("One. Two. Three.") == 3
    assert v.count_sentences("Only one sentence") == 1


def test_decimals_and_percent_do_not_split():
    assert v.count_sentences("The expense ratio is 0.73%. The exit load is 1%.") == 2


def test_abbreviations_do_not_split():
    assert v.count_sentences("The MD is Mr. Navneet Munot. The fee is Rs. 500.") == 2


def test_rupee_start_counts_as_new_sentence():
    assert v.count_sentences("Minimum SIP applies. ₹100 is the amount.") == 2


def test_truncate_keeps_first_n():
    assert v.truncate_sentences("A one. B two. C three. D four.", 3) == "A one. B two. C three."


def test_policy_catches_advice_and_performance():
    for bad in [
        "You should invest in this fund.",
        "I recommend the mid cap fund.",
        "It is a good investment.",
        "The 5Y CAGR is high.",
        "It gave 15% returns last year.",
        "Annualised returns were strong.",
        "It will outperform the benchmark.",
        "Returns of 12 percent",
    ]:
        assert v.violates_policy(bad), bad


def test_policy_allows_plain_facts_and_tax_wording():
    for ok in [
        "The expense ratio is 0.73%.",
        "The exit load is 1% if redeemed within 1 year.",
        "If you redeem within one year, returns are taxed at 20%.",
        "The benchmark is NIFTY Midcap 150 Total Return Index.",
        "The lock-in period is 3 years.",
    ]:
        assert not v.violates_policy(ok), ok


def test_clean_markdown():
    assert v.clean_markdown("**0.73%** is the `ratio`") == "0.73% is the ratio"
    assert v.clean_markdown("- first fact") == "first fact"


def test_strip_think_blocks():
    assert strip_think("<think>reasoning here</think>The answer.") == "The answer."
    assert strip_think("<think>never closed and cut off") == ""
    assert strip_think("Plain.") == "Plain."


def test_user_prompt_contains_context_and_question():
    p = build_user_prompt("What is X?", ["chunk a", "chunk b"])
    assert "[1] chunk a" in p and "[2] chunk b" in p and "QUESTION: What is X?" in p
