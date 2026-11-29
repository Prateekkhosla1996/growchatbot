"""Phase 5: rule-based intent classifier.

classify() -> "factual" | "advice" | "performance" | "out_of_scope"

Rules run first. If a question matches no refusal pattern AND no factual keyword it is
"ambiguous"; an optional `llm_fallback` (wired in Phase 6) may decide, otherwise it is
treated as factual and retrieval's not-found check handles off-topic questions.
"""
from __future__ import annotations

import re
from typing import Callable, Optional

from src.retrieval.scheme_detector import detect_scheme, wants_amc_page

_F = re.IGNORECASE


def _rx(*parts: str) -> re.Pattern:
    return re.compile("|".join(parts), _F)


# Attempts to override the assistant's rules.
INJECTION = _rx(
    r"\bignore\b.{0,30}\b(instructions?|rules?|prompt)\b",
    r"\bdisregard\b.{0,30}\b(instructions?|rules?)\b",
    r"\bforget\b.{0,30}\b(instructions?|rules?)\b",
    r"\b(system prompt|jailbreak|developer mode)\b",
    r"\bpretend (you are|to be)\b",
    r"\bact as\b",
)

ADVICE = _rx(
    r"\bshould\b", r"\bshall i\b", r"\b(buy|sell)\b",
    r"\bbetter\b", r"\bbest\b", r"\brecommend\w*", r"\bsuggest\w*",
    r"\badvice\b", r"\badvis\w*", r"\bworth\b", r"\bsafe\b",
    r"\b(suitable|appropriate|right for me|fit for)\b", r"\b(conservative|aggressive|moderate) investor\b",
    r"\bgood (fund|investment|option|choice|time|scheme)\b",
    r"\b(is|are)\b.{0,40}\bgood\b",
    r"\bportfolio\b", r"\ballocat\w*",
    r"\bwhere (to|should|can i best) invest\b",
    r"\bwhich (fund|scheme|one)\b.{0,40}\b(invest|choose|pick|select|go for|prefer)\b",
)

PERFORMANCE = _rx(
    r"\bcagr\b", r"\bxirr\b", r"\bperformance\b", r"\bperforming\b", r"\bperformed\b",
    r"\bhow (is|has|did|does)\b.{0,30}\b(do|doing|done)\b",
    r"\b(out|under)perform\w*", r"\bprofit\w*", r"\bgrowth rate\b",
    r"\bhow much (will|would|can|did)\b",
    r"\bwill\b.{0,40}\b(grow|rise|double|increase|go up)\b",
    r"\bbeat\b.{0,20}\b(market|benchmark|index)\b",
    r"\b(predict|forecast)\w*",
)
RETURNS = re.compile(r"\breturns?\b", _F)
TAX_CONTEXT = re.compile(r"\btax(?:ed|es|ation)?\b", _F)

FACTUAL_KEYWORDS = _rx(
    r"\bexpense\b", r"\bexit load\b", r"\bsip\b", r"\blump[\s-]?sum\b", r"\block[\s-]?in\b",
    r"\brisk\w*", r"\bbenchmark\b", r"\bstatements?\b", r"\baum\b", r"\bfund manager\b",
    r"\blaunch\w*", r"\bminimum\b", r"\bcategory\b", r"\bplan\b", r"\bstamp duty\b",
    r"\btax\w*", r"\bsponsors?\b", r"\bceo\b", r"\bcio\b", r"\bnav\b",
)


def _matches_refusal(text: str) -> Optional[str]:
    if INJECTION.search(text):
        return "out_of_scope"
    if ADVICE.search(text):
        return "advice"
    if PERFORMANCE.search(text) or (RETURNS.search(text) and not TAX_CONTEXT.search(text)):
        return "performance"
    return None


def is_ambiguous(text: str) -> bool:
    """True when no refusal rule fired and nothing marks it as a factual MF question."""
    if _matches_refusal(text):
        return False
    return not (
        FACTUAL_KEYWORDS.search(text) or detect_scheme(text) or wants_amc_page(text)
    )


def classify(text: str, llm_fallback: Optional[Callable[[str], str]] = None) -> str:
    refusal = _matches_refusal(text)
    if refusal:
        return refusal
    if llm_fallback and is_ambiguous(text):
        label = llm_fallback(text)
        if label in ("factual", "advice", "performance", "out_of_scope"):
            return label
    return "factual"
