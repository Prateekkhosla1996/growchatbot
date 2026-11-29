"""Phase 3: ChromaDB persistent store."""
from __future__ import annotations

import os

import chromadb

from src.config import ROOT, settings


def get_client() -> "chromadb.ClientAPI":
    # CHROMA_PATH lets a second index (e.g. the ONNX one) live beside the default for testing.
    path = os.getenv("CHROMA_PATH")
    return chromadb.PersistentClient(path=str(ROOT / (path or settings.chroma.path)))


def get_collection(client=None):
    client = client or get_client()
    return client.get_or_create_collection(
        name=settings.chroma.collection, metadata={"hnsw:space": "cosine"}
    )


def reset_collection(client=None):
    client = client or get_client()
    try:
        client.delete_collection(settings.chroma.collection)
    except Exception:
        pass  # nothing to delete
    return get_collection(client)
