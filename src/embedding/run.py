"""Phase 3 CLI:  python -m src.embedding.run [--reset]"""
from __future__ import annotations

import argparse
import json
import sys

from src.config import ROOT
from src.embedding.embedder import embed
from src.embedding.store import get_client, get_collection, reset_collection

BATCH = 32


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Embed chunks into ChromaDB.")
    ap.add_argument("--reset", action="store_true", help="delete and rebuild the collection")
    args = ap.parse_args(argv)

    path = ROOT / "data" / "chunks.jsonl"
    if not path.exists():
        print("Missing data/chunks.jsonl; run `python -m src.chunking.run` first.")
        return 1
    chunks = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]

    client = get_client()
    col = reset_collection(client) if args.reset else get_collection(client)

    for i in range(0, len(chunks), BATCH):
        batch = chunks[i : i + BATCH]
        col.upsert(
            ids=[c["id"] for c in batch],
            documents=[c["text"] for c in batch],
            embeddings=embed([c["text"] for c in batch]),
            metadatas=[c["metadata"] for c in batch],
        )

    # Drop stale ids (chunks that no longer exist after re-chunking).
    stale = set(col.get()["ids"]) - {c["id"] for c in chunks}
    if stale:
        col.delete(ids=sorted(stale))

    print(f"Collection '{col.name}': {col.count()} records (chunks file: {len(chunks)})")
    sample = col.get(ids=[chunks[0]["id"]], include=["documents", "metadatas", "embeddings"])
    print("Sample id:      ", sample["ids"][0])
    print("Sample metadata:", sample["metadatas"][0])
    print("Embedding dim:  ", len(sample["embeddings"][0]))
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
