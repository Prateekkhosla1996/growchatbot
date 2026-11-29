"""Phase 4 CLI:  python -m src.retrieval.cli "expense ratio of mid cap" """
from __future__ import annotations

import sys

from src.retrieval.retriever import retrieve


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        print('Usage: python -m src.retrieval.cli "your question"')
        return 1
    r = retrieve(" ".join(argv))
    print(f"Query:  {r.query}")
    print(f"Scheme filter: {r.scheme or '-'}   best score: {r.best_score:.3f}   found: {r.found}   ambiguous: {r.ambiguous}")
    print(f"Citation URL:  {r.top_url if r.found else '-'}\n")
    for i, c in enumerate(r.chunks, 1):
        print(f"{i}. [{c.score:.3f}] {c.id}")
        print(f"   {c.text[:160]}{'...' if len(c.text) > 160 else ''}")
        print(f"   {c.metadata['source_url']}\n")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
