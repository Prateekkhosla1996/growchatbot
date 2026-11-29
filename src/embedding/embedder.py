"""Phase 3: all-MiniLM-L6-v2 embeddings (local, 384-dim)."""
from __future__ import annotations

from functools import lru_cache
from typing import List

from src.config import settings


@lru_cache(maxsize=1)
def get_model():
    from sentence_transformers import SentenceTransformer  # heavy import, load once

    return SentenceTransformer(settings.embedding_model)


def embed(texts: List[str]) -> List[List[float]]:
    """L2-normalised embeddings, so cosine similarity == dot product."""
    vectors = get_model().encode(
        texts, normalize_embeddings=True, show_progress_bar=False, convert_to_numpy=True
    )
    return vectors.tolist()
