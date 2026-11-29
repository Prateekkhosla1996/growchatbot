"""Phase 6: post-generation validators (PRD constraints C4, C5, C6, C8)."""
from __future__ import annotations

import re
from typing import List

_URL = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
_ABBREV = ("Mr.", "Ms.", "Mrs.", "Dr.", "Rs.", "Ltd.", "Pvt.", "Inc.", "approx.", "No.", "vs.", "e.g.", "i.e.")
_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9₹\"'(\[])")

# Wording the ANSWER must never contain (advice, or performance claims).
_POLICY = re.compile(
    r"\byou should\b|\bi (?:suggest|advise|recommend)\b|\brecommend\w*|\bgood (?:investment|fund|choice|option)\b"
    r"|\bcagr\b|\bxirr\b|\bannuali[sz]ed\b|\b(?:out|under)perform\w*"
    r"|\b\d+(?:\.\d+)?\s*%\s*(?:p\.?a\.?\s*)?(?:returns?|gains?)\b|\breturns? (?:of|was|were|is|are)\s+\d",
    re.IGNORECASE,
)


def strip_urls(text: str) -> str:
    return re.sub(r"\s{2,}", " ", _URL.sub("", text)).strip()


def split_sentences(text: str) -> List[str]:
    protected = text.strip()
    for ab in _ABBREV:
        protected = protected.replace(ab, ab[:-1] + "\u0000")
    parts = _SPLIT.split(protected)
    return [p.replace("\u0000", ".").strip() for p in parts if p.strip()]


def count_sentences(text: str) -> int:
    return len(split_sentences(text))


def truncate_sentences(text: str, n: int = 3) -> str:
    return " ".join(split_sentences(text)[:n])


def violates_policy(text: str) -> bool:
    return bool(_POLICY.search(text))


def clean_markdown(text: str) -> str:
    """Models sometimes bold facts or bullet them; the UI renders plain text."""
    text = re.sub(r"[*`#]+", "", text)
    return re.sub(r"^\s*[-•]\s+", "", text, flags=re.MULTILINE).strip()
