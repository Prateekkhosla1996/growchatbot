"""Phase 4: top-k retrieval from ChromaDB with scheme filtering and a not-found signal."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Optional

from src.config import settings
from src.embedding.embedder import embed
from src.embedding.store import get_collection
from src.retrieval.scheme_detector import detect_scheme, wants_amc_page


@dataclass
class RetrievedChunk:
    id: str
    text: str
    metadata: dict
    score: float  # cosine similarity, higher is better


@dataclass
class RetrievalResult:
    query: str
    chunks: List[RetrievedChunk] = field(default_factory=list)
    scheme: Optional[str] = None  # detected scheme filter, if any
    found: bool = False
    best_score: float = 0.0
    ambiguous: bool = False  # no scheme named; several schemes match equally well

    @property
    def top_url(self) -> Optional[str]:
        return self.chunks[0].metadata["source_url"] if self.chunks else None


def retrieve(query: str, top_k: Optional[int] = None) -> RetrievalResult:
    cfg = settings.retrieval
    top_k = top_k or cfg.top_k

    scheme = detect_scheme(query)
    if scheme:
        where = {"scheme": scheme}
    elif wants_amc_page(query):
        where = {"page_type": "amc"}
    else:
        where = None

    col = get_collection()
    kwargs = {"query_embeddings": embed([query]), "n_results": top_k,
              "include": ["documents", "metadatas", "distances"]}
    if where:
        kwargs["where"] = where
    res = col.query(**kwargs)

    chunks = [
        RetrievedChunk(id=i, text=d, metadata=m, score=round(1 - dist, 4))
        for i, d, m, dist in zip(res["ids"][0], res["documents"][0],
                                 res["metadatas"][0], res["distances"][0])
    ]
    best = chunks[0].score if chunks else 0.0
    found = bool(chunks) and best >= cfg.min_similarity

    # A statement question is only answerable if a chunk actually talks about statements;
    # otherwise a loosely similar AMC chunk would pass the similarity threshold.
    if found and re.search(r"\bstatements?\b", query.lower()):
        found = any("statement" in c.text.lower() for c in chunks)

    return RetrievalResult(
        query=query, chunks=chunks, scheme=scheme, found=found, best_score=best,
        ambiguous=found and not scheme and not where and _is_ambiguous(chunks),
    )


def _is_ambiguous(chunks: List[RetrievedChunk], margin: float = 0.05) -> bool:
    """No scheme named and the same section matches several schemes about equally."""
    top = chunks[0]
    same = {
        c.metadata["scheme"] for c in chunks
        if c.metadata["section"] == top.metadata["section"]
        and top.score - c.score <= margin
    }
    return len(same) > 1
