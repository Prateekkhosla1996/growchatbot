"""Phase 2 CLI:  python -m src.chunking.run"""
from __future__ import annotations

import json
import sys
from collections import Counter

from src.chunking.chunker import build_chunks, est_tokens
from src.config import ROOT, settings


def main() -> int:
    clean_dir = ROOT / settings.loading.clean_dir
    out_path = ROOT / "data" / "chunks.jsonl"
    chunks = []
    for page in settings.pages:
        path = clean_dir / f"{page.slug}.json"
        if not path.exists():
            print(f"Missing {path.name}; run `python -m src.loading.run` first.")
            return 1
        doc = json.loads(path.read_text(encoding="utf-8"))
        chunks.extend(build_chunks(doc, page.slug))

    with open(out_path, "w", encoding="utf-8") as f:
        for c in chunks:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")

    per_scheme = Counter(c["metadata"]["scheme"] for c in chunks)
    per_section = Counter(c["metadata"]["section"] for c in chunks)
    lengths = [est_tokens(c["text"]) for c in chunks]
    print(f"Wrote {len(chunks)} chunks to {out_path.relative_to(ROOT)}\n")
    print("Chunks per scheme:")
    for k, v in per_scheme.items():
        print(f"  {v:>3}  {k}")
    print("Chunks per section:")
    for k, v in per_section.items():
        print(f"  {v:>3}  {k}")
    print(f"\nEst. tokens per chunk: min {min(lengths)}, avg {sum(lengths)//len(lengths)}, max {max(lengths)}")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
