"""Phase 1 CLI:  python -m src.loading.run [--refresh]"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from src.config import ROOT, settings
from src.loading.fetcher import fetch
from src.loading.parser import AMC_KEYS, SCHEME_KEYS, parse


def _row(slug: str, nbytes: int, found: str, parser: str, note: str = "") -> str:
    return f"{slug:<16} {nbytes:>9} {found:>7}  {parser:<10} {note}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Fetch and clean the 5 allow-listed pages.")
    ap.add_argument("--refresh", action="store_true", help="re-fetch even if already saved")
    args = ap.parse_args(argv)

    raw_dir = ROOT / settings.loading.raw_dir
    clean_dir = ROOT / settings.loading.clean_dir
    raw_dir.mkdir(parents=True, exist_ok=True)
    clean_dir.mkdir(parents=True, exist_ok=True)

    print(_row("page", 0, "facts", "parser").replace(" 0", "  bytes", 1))
    failures = 0
    for page in settings.pages:
        clean_path: Path = clean_dir / f"{page.slug}.json"
        if clean_path.exists() and not args.refresh:
            doc = json.loads(clean_path.read_text(encoding="utf-8"))
            print(_row(page.slug, len(doc["text"]), "-", doc.get("parser", "?"), "skipped (already fetched)"))
            continue
        try:
            html = fetch(page.url)
            parsed = parse(html, page.page_type)
        except Exception as err:  # keep going; report at the end
            failures += 1
            print(_row(page.slug, 0, "-", "-", f"FAILED: {err}"))
            continue

        (raw_dir / f"{page.slug}.html").write_text(html, encoding="utf-8")
        doc = {
            "source_url": page.url,
            "scheme": page.scheme,  # from config, not scraped
            "page_type": page.page_type,
            "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "parser": parsed.parser,
            "text": parsed.text,
            "facts": parsed.facts,
        }
        clean_path.write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")

        keys = AMC_KEYS if page.page_type == "amc" else SCHEME_KEYS
        hit = sum(1 for k in keys if parsed.facts.get(k))
        missing = [k for k in keys if not parsed.facts.get(k)]
        print(_row(page.slug, len(html), f"{hit}/{len(keys)}", parsed.parser,
                   f"missing: {', '.join(missing)}" if missing else ""))

    return 1 if failures else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
