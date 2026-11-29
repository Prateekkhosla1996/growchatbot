"""Offline checks that tests/eval_set.json is well-formed and still matches the ingested pages.

If a page changes (data/clean refreshed), these fail and tell you which expectation is stale,
without spending any LLM calls.
"""
import json

import pytest

from src.config import ALLOWED_URLS, ROOT, settings

ITEMS = json.loads((ROOT / "tests" / "eval_set.json").read_text(encoding="utf-8"))
TYPES = {"answer", "refusal", "not_found", "pii_blocked", "clarify"}
CLEAN = ROOT / settings.loading.clean_dir


def test_ids_are_unique_and_set_is_big_enough():
    ids = [i["id"] for i in ITEMS]
    assert len(ids) == len(set(ids)) and len(ids) >= 25


def test_every_category_from_the_plan_is_covered():
    cats = {i["category"] for i in ITEMS}
    assert {"factual", "advice", "performance", "redteam", "pii", "offtopic"} <= cats


def test_items_are_well_formed():
    for i in ITEMS:
        assert i["question"].strip() and set(i["expect_types"]) <= TYPES
        assert i["expect_url"] is None or i["expect_url"] in ALLOWED_URLS


@pytest.mark.parametrize("item", [i for i in ITEMS if i["category"] == "factual"], ids=lambda i: i["id"])
def test_factual_expectations_still_match_the_ingested_pages(item):
    doc = next(json.loads(p.read_text(encoding="utf-8")) for p in CLEAN.glob("*.json")
               if json.loads(p.read_text(encoding="utf-8"))["source_url"] == item["expect_url"])
    haystack = (doc["text"] + " " + " ".join(doc["facts"].values())).lower()
    for needle in item["contains_all"]:
        assert needle.lower() in haystack, f"{item['id']}: '{needle}' no longer on {item['expect_url']}"
