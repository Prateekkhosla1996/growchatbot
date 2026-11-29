"""Phase 2 tests. Need `python -m src.loading.run` and `python -m src.chunking.run` first."""
import json
from collections import defaultdict

from src.chunking.chunker import build_chunks, est_tokens, split_long
from src.chunking.sections import MAX_TOKENS
from src.config import ALLOWED_URLS, ROOT, settings

META_FIELDS = {"source_url", "scheme", "page_type", "fetched_at", "section"}


def _load_chunks():
    path = ROOT / "data" / "chunks.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def _build_all():
    out = []
    for p in settings.pages:
        doc = json.loads((ROOT / settings.loading.clean_dir / f"{p.slug}.json").read_text(encoding="utf-8"))
        out.extend(build_chunks(doc, p.slug))
    return out


def test_every_chunk_has_metadata_and_allowed_url():
    for c in _load_chunks():
        assert META_FIELDS <= set(c["metadata"])
        assert c["metadata"]["source_url"] in ALLOWED_URLS


def test_no_empty_or_oversized_chunks():
    for c in _load_chunks():
        assert c["text"].strip()
        assert est_tokens(c["text"]) <= MAX_TOKENS


def test_ids_unique_and_stable_across_runs():
    first = [c["id"] for c in _build_all()]
    second = [c["id"] for c in _build_all()]
    assert first == second
    assert len(first) == len(set(first))
    assert first == [c["id"] for c in _load_chunks()]


def test_each_scheme_has_core_sections():
    sections = defaultdict(set)
    for c in _load_chunks():
        sections[c["metadata"]["source_url"]].add(c["metadata"]["section"])
    for p in settings.pages:
        if p.page_type == "scheme":
            assert {"expense_exit_load", "min_investment", "riskometer_benchmark"} <= sections[p.url]


def test_chunks_are_self_describing():
    # every chunk starts with its scheme name so it makes sense after retrieval
    for c in _load_chunks():
        assert c["text"].startswith(c["metadata"]["scheme"])


def test_no_outbound_urls_in_chunk_text():
    for c in _load_chunks():
        assert "http" not in c["text"].lower()


def test_fact_values_land_in_the_right_chunk():
    by_id = {c["id"]: c["text"] for c in _load_chunks()}
    assert "3 years" in by_id["hdfc-elss::tax_lock_in::0"]
    assert "0.73%" in by_id["hdfc-mid-cap::expense_exit_load::0"]
    assert "Very High" in by_id["hdfc-large-cap::riskometer_benchmark::0"]


def test_split_long_respects_cap_and_overlaps():
    text = " ".join(f"Sentence number {i} has a few words in it." for i in range(300))
    pieces = split_long(text)
    assert len(pieces) > 1
    assert all(est_tokens(p) <= MAX_TOKENS for p in pieces)
    assert pieces[0].split(". ")[-1] in pieces[1]  # overlap carried forward


def test_short_text_not_split():
    assert split_long("One short sentence.") == ["One short sentence."]
