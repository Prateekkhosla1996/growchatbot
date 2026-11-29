"""Phase 4 tests. Need the ChromaDB index (`python -m src.embedding.run --reset`)."""
import pytest

from src.config import ALLOWED_URLS
from src.retrieval.retriever import retrieve
from src.retrieval.scheme_detector import detect_scheme, wants_amc_page

LARGE = "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth"
FLEXI = "https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth"
ELSS = "https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth"
MID = "https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth"
AMC = "https://groww.in/mutual-funds/amc/hdfc-mutual-funds"

SEEDS = [
    ("Expense ratio of HDFC Mid Cap Fund", MID),
    ("ELSS lock-in?", ELSS),
    ("Minimum SIP for large cap", LARGE),
    ("Benchmark of flexi cap", FLEXI),
    ("Exit load of HDFC Large Cap", LARGE),
    ("What is the riskometer of HDFC ELSS?", ELSS),
    ("Who is the fund manager of mid cap fund?", MID),
    ("What is the AUM of flexi cap fund?", FLEXI),
    ("minimum lumpsum for ELSS", ELSS),
    ("exit load for tax saver", ELSS),
    ("Who is the CEO of HDFC Mutual Fund?", AMC),
    ("What is the lock-in period?", ELSS),
]

OFF_TOPIC = ["What's the weather today", "Who won the cricket world cup",
             "Best pizza recipe", "How to learn python programming", "capital of France"]


@pytest.mark.parametrize("query,expected", SEEDS)
def test_seed_question_hits_expected_page(query, expected):
    r = retrieve(query)
    assert r.found
    assert r.top_url == expected
    assert r.top_url in ALLOWED_URLS


@pytest.mark.parametrize("query", OFF_TOPIC)
def test_off_topic_is_not_found(query):
    assert retrieve(query).found is False


def test_statement_question_is_not_found():
    # No source page describes statement downloads (PRD open item).
    r = retrieve("How do I download my capital-gains statement?")
    assert r.found is False


def test_scheme_filter_restricts_results():
    r = retrieve("exit load of HDFC Large Cap", top_k=4)
    assert {c.metadata["source_url"] for c in r.chunks} == {LARGE}


def test_unnamed_scheme_is_flagged_ambiguous():
    r = retrieve("expense ratio?")
    assert r.found and r.scheme is None and r.ambiguous


def test_named_scheme_is_not_ambiguous():
    assert retrieve("expense ratio of mid cap").ambiguous is False


def test_scores_are_ranked_descending():
    scores = [c.score for c in retrieve("minimum SIP", top_k=4).chunks]
    assert scores == sorted(scores, reverse=True)


# ---- detector unit tests (no index needed)
@pytest.mark.parametrize("query,slug_word", [
    ("large cap exit load", "Large Cap"), ("largecap", "Large Cap"),
    ("flexicap benchmark", "Flexi Cap"), ("equity fund expense ratio", "Flexi Cap"),
    ("ELSS", "ELSS"), ("tax saver fund", "ELSS"), ("midcap SIP", "Mid Cap"),
    ("what is the lock-in", "ELSS"),
])
def test_detect_scheme(query, slug_word):
    assert slug_word in detect_scheme(query)


def test_named_scheme_beats_lock_in_alias():
    assert "Large Cap" in detect_scheme("lock-in of large cap")


def test_multiple_schemes_returns_none():
    assert detect_scheme("compare mid cap and large cap") is None


def test_wants_amc_page():
    assert wants_amc_page("download capital gains statement")
    assert wants_amc_page("who is the CEO")
    assert not wants_amc_page("expense ratio of mid cap")
