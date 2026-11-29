"""Phase 3: all-MiniLM-L6-v2 embeddings (384-dim).

Two interchangeable backends for the SAME model, chosen with EMBEDDING_BACKEND:
  - "sentence-transformers" (default): PyTorch; used for local development and the test suite.
  - "onnx": ONNX Runtime via ChromaDB's bundled runner; no PyTorch, so the process fits in
    ~512 MB. Used in the production container.
An index must be built and queried with the same backend (run `python -m src.embedding.run --reset`).
"""
from __future__ import annotations

import os
from functools import lru_cache
from typing import List

from src.config import settings


def backend() -> str:
    return os.getenv("EMBEDDING_BACKEND", "sentence-transformers").strip().lower()


@lru_cache(maxsize=1)
def get_model():
    if backend() == "onnx":
        from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2

        return ONNXMiniLM_L6_V2()
    from sentence_transformers import SentenceTransformer  # heavy import, load once

    return SentenceTransformer(settings.embedding_model)


def embed(texts: List[str]) -> List[List[float]]:
    """L2-normalised embeddings, so cosine similarity == dot product."""
    model = get_model()
    if backend() == "onnx":
        import numpy as np

        vectors = np.asarray(model(texts), dtype="float64")
        vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)  # make normalisation explicit
        return vectors.tolist()
    return model.encode(
        texts, normalize_embeddings=True, show_progress_bar=False, convert_to_numpy=True
    ).tolist()
