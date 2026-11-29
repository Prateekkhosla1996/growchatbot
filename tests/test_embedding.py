"""Phase 3 tests. Need `python -m src.embedding.run --reset` first."""
import json

from src.config import ROOT
from src.embedding.embedder import embed
from src.embedding.store import get_collection


def _chunks():
    path = ROOT / "data" / "chunks.jsonl"
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines()]


def test_embedding_dimension_is_384():
    vecs = embed(["exit load", "expense ratio"])
    assert len(vecs) == 2 and all(len(v) == 384 for v in vecs)


def test_onnx_backend_matches_pytorch_backend(monkeypatch):
    """Production uses ONNX (no PyTorch); it must be the same model, so vectors must agree."""
    import numpy as np

    from src.embedding import embedder

    texts = ["What is the exit load?", "HDFC Mid Cap Fund - Expense ratio and exit load."]
    monkeypatch.setenv("EMBEDDING_BACKEND", "sentence-transformers")
    embedder.get_model.cache_clear()
    st = np.array(embedder.embed(texts))
    monkeypatch.setenv("EMBEDDING_BACKEND", "onnx")
    embedder.get_model.cache_clear()
    try:
        ox = np.array(embedder.embed(texts))
    finally:
        monkeypatch.undo()
        embedder.get_model.cache_clear()
    assert ox.shape == st.shape == (2, 384)
    assert np.allclose(np.linalg.norm(ox, axis=1), 1.0, atol=1e-6)
    assert (np.sum(ox * st, axis=1) > 0.99).all()  # cosine similarity between backends


def test_embeddings_are_normalised():
    v = embed(["minimum SIP"])[0]
    assert abs(sum(x * x for x in v) - 1.0) < 1e-3


def test_collection_count_matches_chunks_file():
    assert get_collection().count() == len(_chunks())


def test_upsert_is_idempotent():
    col = get_collection()
    before = col.count()
    chunks = _chunks()[:5]
    col.upsert(
        ids=[c["id"] for c in chunks],
        documents=[c["text"] for c in chunks],
        embeddings=embed([c["text"] for c in chunks]),
        metadatas=[c["metadata"] for c in chunks],
    )
    assert col.count() == before


def test_exit_load_query_returns_exit_load_chunk():
    res = get_collection().query(query_embeddings=embed(["what is the exit load"]), n_results=1)
    assert res["metadatas"][0][0]["section"] == "expense_exit_load"


def test_scheme_filter_returns_that_scheme():
    res = get_collection().query(
        query_embeddings=embed(["lock-in period"]),
        n_results=1,
        where={"scheme": "HDFC ELSS Tax Saver Fund Direct Plan Growth"},
    )
    assert res["ids"][0][0] == "hdfc-elss::tax_lock_in::0"


def test_every_record_has_allowed_url_metadata():
    from src.config import ALLOWED_URLS

    got = get_collection().get(include=["metadatas"])
    assert all(m["source_url"] in ALLOWED_URLS for m in got["metadatas"])
