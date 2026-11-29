"""Phase 1 tests. File-based tests need `python -m src.loading.run` to have been run."""
import json
from datetime import datetime
from unittest import mock

import pytest

from src.config import ALLOWED_URLS, ROOT, settings
from src.loading import fetcher
from src.loading.parser import parse_amc, parse_scheme

CLEAN = ROOT / settings.loading.clean_dir


def _docs():
    files = sorted(CLEAN.glob("*.json"))
    return [json.loads(f.read_text(encoding="utf-8")) for f in files]


def test_config_has_exactly_five_urls():
    assert len(settings.urls) == 5
    assert len(ALLOWED_URLS) == 5


def test_five_clean_files_exist():
    assert len(list(CLEAN.glob("*.json"))) == 5


def test_each_doc_is_well_formed():
    for d in _docs():
        assert d["text"].strip()
        assert d["source_url"] in ALLOWED_URLS
        datetime.strptime(d["fetched_at"], "%Y-%m-%dT%H:%M:%SZ")
        assert d["page_type"] in ("amc", "scheme")


def test_page_types_match_config():
    by_url = {d["source_url"]: d["page_type"] for d in _docs()}
    for p in settings.pages:
        assert by_url[p.url] == p.page_type
    assert sum(t == "amc" for t in by_url.values()) == 1


def test_scheme_pages_have_core_facts():
    schemes = [d for d in _docs() if d["page_type"] == "scheme"]
    assert len(schemes) == 4
    for d in schemes:
        for key in ("expense_ratio", "exit_load", "min_sip"):
            assert d["facts"].get(key), f"{d['scheme']} missing {key}"


def test_elss_lock_in_is_three_years():
    elss = next(d for d in _docs() if "ELSS" in d["scheme"])
    assert elss["facts"]["lock_in"] == "3 years"


def test_facts_are_tidy_strings():
    for d in _docs():
        for v in d["facts"].values():
            assert v == v.strip() and "\n" not in v


def test_no_return_figures_leak_into_text():
    # PRD C4: returns / analysis / peer data must not be ingested.
    for d in _docs():
        assert "annualised" not in d["text"].lower()
        assert "category average" not in d["text"].lower()


def test_fetch_rejects_url_outside_allow_list():
    with mock.patch("src.loading.fetcher.requests.get") as get:
        with pytest.raises(fetcher.DisallowedURLError):
            fetcher.fetch("https://groww.in/mutual-funds/hdfc-small-cap-fund-direct-growth")
        get.assert_not_called()


def test_fetch_only_requests_the_given_allowed_url():
    resp = mock.Mock(text="<html></html>", encoding="utf-8")
    resp.raise_for_status.return_value = None
    with mock.patch("src.loading.fetcher.requests.get", return_value=resp) as get:
        for url in settings.urls:
            fetcher.fetch(url)
        requested = [c.args[0] for c in get.call_args_list]
    assert requested == settings.urls


def test_parse_scheme_handles_missing_data():
    assert parse_scheme({"props": {"pageProps": {}}}) is None
    assert parse_amc({"props": {"pageProps": {}}}) is None
