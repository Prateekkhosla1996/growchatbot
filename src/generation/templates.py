"""Phase 5: fixed response templates. Every response carries at most one allow-listed link."""
from __future__ import annotations

from typing import Optional

from src.config import settings
from src.retrieval.scheme_detector import detect_scheme

PII_BLOCKED = (
    "Please don't share personal information such as PAN, Aadhaar, account numbers, "
    "OTPs, emails or phone numbers. Ask a general question about the schemes instead."
)
ADVICE_REFUSAL = (
    "I can only share facts about mutual fund schemes, not investment advice. "
    "You can review the scheme details here."
)
PERFORMANCE_REFUSAL = (
    "I don't compute or compare returns. Please refer to the official scheme page "
    "for factsheet and performance information."
)
OUT_OF_SCOPE = (
    "I can only answer factual questions about the HDFC Mutual Fund schemes in my sources "
    "(expense ratio, exit load, minimum SIP, lock-in, riskometer, benchmark). "
    "Facts-only, no investment advice."
)
NOT_FOUND = "I couldn't find that in the official sources I have. The closest page is linked below."
NEED_SCHEME = (
    "Which scheme do you mean? I have HDFC Large Cap, Flexi Cap, ELSS Tax Saver and Mid Cap."
)

_AMC_URL = next(p.url for p in settings.pages if p.page_type == "amc")
_URL_BY_SCHEME = {p.scheme: p.url for p in settings.pages}


def link_for(query: str) -> str:
    """Educational/factsheet link: the named scheme's page, else the AMC page."""
    scheme = detect_scheme(query)
    return _URL_BY_SCHEME.get(scheme, _AMC_URL) if scheme else _AMC_URL


def refusal_for(intent: str, query: str) -> Optional[dict]:
    """Build the response dict for a non-factual intent, or None if factual."""
    message = {
        "advice": ADVICE_REFUSAL,
        "performance": PERFORMANCE_REFUSAL,
        "out_of_scope": OUT_OF_SCOPE,
    }.get(intent)
    if message is None:
        return None
    return {"answer": message, "source_url": link_for(query), "type": "refusal"}


def pii_response() -> dict:
    return {"answer": PII_BLOCKED, "source_url": None, "type": "pii_blocked"}


def not_found_response(url: Optional[str]) -> dict:
    return {"answer": NOT_FOUND, "source_url": url or _AMC_URL, "type": "not_found"}


def need_scheme_response() -> dict:
    return {"answer": NEED_SCHEME, "source_url": _AMC_URL, "type": "clarify"}
