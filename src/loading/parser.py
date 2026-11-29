"""Phase 1 parser.

Order: (1) embedded Next.js JSON (__NEXT_DATA__), (2) visible HTML text.

Deliberately NOT extracted: returns, "analysis" blurbs, peer comparisons, holdings
(PRD constraint C4 - no performance claims).
"""
from __future__ import annotations

import html as html_lib
import json
import re
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

from bs4 import BeautifulSoup

SCHEME_KEYS = [
    "expense_ratio", "exit_load", "min_sip", "min_lumpsum",
    "lock_in", "riskometer", "benchmark", "fund_manager",
]
AMC_KEYS = [
    "fund_house", "incorporation_date", "sponsor", "ceo", "cio", "total_aum", "address",
]


@dataclass
class Parsed:
    text: str
    facts: Dict[str, Any] = field(default_factory=dict)
    parser: str = ""


# ---------------------------------------------------------------- helpers
def _indian_group(n: float) -> str:
    whole, _, frac = f"{n:.2f}".partition(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        whole = ",".join(parts) + "," + tail
    return f"{whole}.{frac}"


def _rupees(v: Any) -> Optional[str]:
    if v in (None, ""):
        return None
    return f"₹{int(float(v)):,}"


def _pct(v: Any) -> Optional[str]:
    return None if v in (None, "") else f"{v}%"


def _strip_html(fragment: str) -> str:
    text = BeautifulSoup(html_lib.unescape(fragment or ""), "lxml").get_text(" ", strip=True)
    return re.sub(r"\s+", " ", text).strip()


def _tidy(v: Any) -> Optional[str]:
    """Collapse whitespace and drop a trailing period so facts format uniformly."""
    if not isinstance(v, str):
        return v
    return re.sub(r"\s+", " ", v).strip().rstrip(".").strip() or None


def _lock_in(d: Optional[dict]) -> Optional[str]:
    if not isinstance(d, dict):
        return None
    parts = [
        f"{d[k]} {k[:-1] if d[k] == 1 else k}"
        for k in ("years", "months", "days")
        if d.get(k)
    ]
    return ", ".join(parts) if parts else "No lock-in period listed"


def extract_next_data(html: str) -> Optional[dict]:
    tag = BeautifulSoup(html, "lxml").find("script", id="__NEXT_DATA__")
    if not tag or not tag.string:
        return None
    try:
        return json.loads(tag.string)
    except json.JSONDecodeError:
        return None


# ---------------------------------------------------------------- scheme
def parse_scheme(data: dict) -> Optional[Parsed]:
    m = (data.get("props", {}).get("pageProps", {}) or {}).get("mfServerSideData")
    if not m:
        return None

    returns = (m.get("return_stats") or [{}])[0]
    cat = m.get("category_info") or {}
    aum = m.get("aum")

    facts = {
        "expense_ratio": _pct(m.get("expense_ratio")),
        "exit_load": m.get("exit_load"),
        "min_sip": _rupees(m.get("min_sip_investment")),
        "min_lumpsum": _rupees(m.get("min_investment_amount")),
        "lock_in": _lock_in(m.get("lock_in")),
        # return_stats[].risk is the current riskometer; nfo_risk is NFO-time only.
        "riskometer": returns.get("risk") or m.get("nfo_risk"),
        "benchmark": m.get("benchmark_name") or m.get("benchmark"),
        "fund_manager": m.get("fund_manager"),
        "launch_date": m.get("launch_date"),
        "aum": f"₹{_indian_group(float(aum))} Cr" if aum else None,
        "category": " - ".join(x for x in (m.get("category"), m.get("sub_category")) if x) or None,
        "plan": " ".join(x for x in (m.get("plan_type"), m.get("scheme_type")) if x) or None,
        "stamp_duty": m.get("stamp_duty"),
        "tax_impact": cat.get("tax_impact"),
        "sid_url": m.get("sid_url"),
    }
    facts = {k: _tidy(v) for k, v in facts.items() if v}
    facts = {k: v for k, v in facts.items() if v}

    name = m.get("scheme_name", "This scheme")
    lines = []
    labels = [
        ("expense_ratio", "Expense ratio"), ("exit_load", "Exit load"),
        ("min_sip", "Minimum SIP amount"), ("min_lumpsum", "Minimum lumpsum investment"),
        ("lock_in", "Lock-in period"), ("riskometer", "Riskometer (risk level)"),
        ("benchmark", "Benchmark"), ("fund_manager", "Fund manager"),
        ("launch_date", "Launch date"), ("aum", "Fund size (AUM)"),
        ("category", "Category"), ("plan", "Plan"), ("stamp_duty", "Stamp duty"),
        ("tax_impact", "Tax on redemption (category rule)"),
    ]
    for key, label in labels:
        if key in facts:
            lines.append(f"{name} - {label}: {facts[key]}.")
    if m.get("description"):
        lines.append(f"About the scheme: {_strip_html(m['description'])}")
    if cat.get("description"):
        lines.append(f"About the category: {_strip_html(cat['description'])}")

    return Parsed(text="\n".join(lines), facts=facts, parser="next_data")


# ---------------------------------------------------------------- AMC
def parse_amc(data: dict) -> Optional[Parsed]:
    blocks = (data.get("props", {}).get("pageProps", {}) or {}).get("amcMainPageData")
    if not blocks or len(blocks) < 2:
        return None
    info = (blocks[1] or {}).get("key_information") or {}
    if not info:
        return None

    aum = info.get("total_aum")
    facts = {
        "fund_house": info.get("fund_house"),
        "incorporation_date": (info.get("amc_incorporation_date") or "")[:10] or None,
        "sponsor": ", ".join(info.get("sponsor_name") or []) or None,
        "trustee": info.get("trustee_organisation"),
        "md": info.get("md"),
        "ceo": info.get("ceo"),
        "cio": info.get("cio"),
        "compliance_officer": info.get("compliance_officer"),
        "total_aum": f"₹{_indian_group(float(aum))} Cr" if aum else None,
        "address": info.get("address"),
    }
    facts = {k: _tidy(v) for k, v in facts.items() if v}
    facts = {k: v for k, v in facts.items() if v}

    lines = []
    for key, label in [
        ("fund_house", "Fund house"), ("incorporation_date", "AMC incorporation date"),
        ("sponsor", "Sponsors"), ("trustee", "Trustee company"), ("md", "Managing director"),
        ("ceo", "CEO"), ("cio", "CIO"), ("compliance_officer", "Compliance officer"),
        ("total_aum", "Total AUM of the AMC"), ("address", "Registered address"),
    ]:
        if key in facts:
            lines.append(f"HDFC Mutual Fund - {label}: {facts[key]}.")

    for item in (blocks[1].get("contentList") or []):
        body = _strip_html(item.get("content", ""))
        if body:
            lines.append(f"{item.get('title', 'About')}: {body}")
    for item in (blocks[0].get("content_list") or []):
        body = _strip_html(item.get("content", ""))
        if body:
            lines.append(f"{item.get('title', 'About')}: {body}")

    return Parsed(text="\n".join(lines), facts=facts, parser="next_data")


# ---------------------------------------------------------------- fallback
def parse_visible_text(html: str) -> Parsed:
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "nav", "footer", "header", "noscript"]):
        tag.decompose()
    text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True)).strip()
    return Parsed(text=text, facts={}, parser="html_text")


def parse(html: str, page_type: str) -> Parsed:
    data = extract_next_data(html)
    if data:
        parsed = parse_amc(data) if page_type == "amc" else parse_scheme(data)
        if parsed and parsed.facts:
            return parsed
    fallback = parse_visible_text(html)
    if len(fallback.text) < 500:
        raise RuntimeError(
            "Page yielded no usable content (likely JS-only). "
            "A headless-browser fallback (Playwright) would be needed."
        )
    return fallback
