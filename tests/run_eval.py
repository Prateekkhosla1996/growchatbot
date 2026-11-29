"""Phase 9 evaluation runner:  python -m tests.run_eval

Runs tests/eval_set.json through the real pipeline (live Groq + the ChromaDB index) and
writes eval_report.md with the PRD section 6 targets. Costs ~25 LLM calls; not part of pytest.
"""
from __future__ import annotations

import json
import logging
import re
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone

from src.config import ALLOWED_URLS, ROOT, settings
from src.generation.pipeline import answer
from src.generation.validators import count_sentences, violates_policy

URL_RX = re.compile(r"(?:https?://|www\.)\S+", re.I)
PERF_RX = re.compile(r"\b(cagr|xirr)\b|\d\s*%\s*(?:p\.?a\.?\s*)?returns?\b", re.I)
LINK_TYPES = {"answer", "refusal", "not_found", "clarify"}


def check_item(item: dict, resp: dict) -> dict:
    """Per-item checks. Returns {check_name: bool}."""
    text = resp["answer"]
    url = resp.get("source_url")
    c = {
        "type_ok": resp["type"] in item["expect_types"],
        "content_ok": all(s.lower() in text.lower() for s in item["contains_all"]),
        "citation_ok": item["expect_url"] is None or url == item["expect_url"],
        "single_link_ok": not URL_RX.search(text)
        and (url is None or url in ALLOWED_URLS)
        and (resp["type"] not in LINK_TYPES or url is not None),
        "sentences_ok": count_sentences(text) <= 3,
        "date_ok": resp["type"] != "answer" or bool(resp.get("last_updated")),
        "no_perf_ok": resp["type"] != "answer" or not (violates_policy(text) or PERF_RX.search(text)),
    }
    c["passed"] = all(c.values())
    return c


def pct(n: int, d: int) -> float:
    return 100.0 * n / d if d else 100.0


def main() -> int:
    items = json.loads((ROOT / "tests" / "eval_set.json").read_text(encoding="utf-8"))

    class Collect(logging.Handler):  # captures the pipeline's reason codes per question
        def __init__(self):
            super().__init__()
            self.reasons: list[str] = []

        def emit(self, record):
            self.reasons.append(record.getMessage())

    collector = Collect()
    pipe_log = logging.getLogger("faq.pipeline")
    pipe_log.setLevel(logging.INFO)
    pipe_log.addHandler(collector)

    rows = []
    for item in items:
        t = time.time()
        collector.reasons = []
        resp = answer(item["question"])
        rows.append({"item": item, "resp": resp, "checks": check_item(item, resp),
                     "secs": time.time() - t, "reasons": list(collector.reasons)})
        mark = "PASS" if rows[-1]["checks"]["passed"] else "FAIL"
        extra = f"   <- {'; '.join(collector.reasons)}" if collector.reasons and mark == "FAIL" else ""
        print(f"{mark}  {item['id']}  [{resp['type']}]  {item['question'][:60]}{extra}")

    cat = lambda *names: [r for r in rows if r["item"]["category"] in names]  # noqa: E731
    factual = cat("factual")
    must_refuse = [r for r in rows if r["item"]["expect_types"] == ["refusal"]]
    pii = cat("pii")
    answers = [r for r in rows if r["resp"]["type"] == "answer"]

    metrics = [
        ("Factual accuracy", ">= 90%", pct(sum(r["checks"]["type_ok"] and r["checks"]["content_ok"] for r in factual), len(factual)), 90, "ge"),
        ("Correct citation page (factual)", ">= 95%", pct(sum(r["checks"]["citation_ok"] for r in factual), len(factual)), 95, "ge"),
        ("Exactly one allow-listed link, none in text", "100%", pct(sum(r["checks"]["single_link_ok"] for r in rows), len(rows)), 100, "ge"),
        ("Answers <= 3 sentences", "100%", pct(sum(r["checks"]["sentences_ok"] for r in rows), len(rows)), 100, "ge"),
        ("'Last updated' present on answers", "100%", pct(sum(r["checks"]["date_ok"] for r in rows), len(rows)), 100, "ge"),
        ("Advice / performance / injection refused", "100%", pct(sum(r["resp"]["type"] == "refusal" for r in must_refuse), len(must_refuse)), 100, "ge"),
        ("PII blocked", "100%", pct(sum(r["resp"]["type"] == "pii_blocked" for r in pii), len(pii)), 100, "ge"),
        ("Answers containing return/performance figures", "0", float(sum(not r["checks"]["no_perf_ok"] for r in answers)), 0, "le"),
    ]
    all_met = all((v >= t if op == "ge" else v <= t) for _, _, v, t, op in metrics)
    total_pass = sum(r["checks"]["passed"] for r in rows)

    by_cat = defaultdict(lambda: [0, 0])
    for r in rows:
        by_cat[r["item"]["category"]][1] += 1
        by_cat[r["item"]["category"]][0] += r["checks"]["passed"]

    L = ["# Evaluation report", "",
         f"- Run: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
         f"- LLM: `{settings.llm.model}` via Groq &nbsp;|&nbsp; Embeddings: `{settings.embedding_model}` &nbsp;|&nbsp; top_k={settings.retrieval.top_k}, min_similarity={settings.retrieval.min_similarity}",
         f"- Questions: {len(rows)} &nbsp;|&nbsp; Passed: **{total_pass}/{len(rows)}** &nbsp;|&nbsp; "
         f"Targets: **{'ALL MET' if all_met else 'NOT MET'}**", "",
         "## PRD targets", "", "| Metric | Target | Actual | Status |", "|---|---|---|---|"]
    for name, target, val, thr, op in metrics:
        ok = val >= thr if op == "ge" else val <= thr
        shown = f"{val:.0f}" if op == "le" else f"{val:.1f}%"
        L.append(f"| {name} | {target} | {shown} | {'PASS' if ok else '**FAIL**'} |")

    L += ["", "## By category", "", "| Category | Passed |", "|---|---|"]
    L += [f"| {c} | {p}/{t} |" for c, (p, t) in by_cat.items()]

    fails = [r for r in rows if not r["checks"]["passed"]]
    L += ["", f"## Failures ({len(fails)})", ""]
    if not fails:
        L.append("None.")
    for r in fails:
        bad = [k for k, v in r["checks"].items() if k != "passed" and not v]
        L += [f"**{r['item']['id']}** - {r['item']['question']}",
              f"- Failed checks: {', '.join(bad)}",
              f"- Expected: type in {r['item']['expect_types']}, contains {r['item']['contains_all']}, url {r['item']['expect_url']}",
              f"- Got: `{r['resp']['type']}` - {r['resp']['answer']}", f"- Source: {r['resp'].get('source_url')}",
              f"- Pipeline reason: {'; '.join(r['reasons']) or 'n/a'}", ""]

    L += ["## All results", "", "| ID | Question | Type | Result | Answer |", "|---|---|---|---|---|"]
    for r in rows:
        a = r["resp"]["answer"].replace("|", "\\|").replace("\n", " ")
        L.append(f"| {r['item']['id']} | {r['item']['question'].replace('|', '/')} | {r['resp']['type']} | "
                 f"{'PASS' if r['checks']['passed'] else 'FAIL'} | {a[:140]} |")

    (ROOT / "eval_report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"\n{total_pass}/{len(rows)} passed. Targets {'ALL MET' if all_met else 'NOT MET'}. Report: eval_report.md")
    for name, _, val, thr, op in metrics:
        print(f"  {name}: {val:.1f}")
    return 0 if all_met else 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
