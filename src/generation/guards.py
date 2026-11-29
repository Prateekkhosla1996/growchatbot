"""Phase 5: PII guard. Runs on raw user input BEFORE retrieval or any LLM call.

Only the *kind* of PII found is ever returned or logged - never the matched text.
"""
from __future__ import annotations

import re
from typing import Optional, Tuple

_F = re.IGNORECASE

# Order matters: more specific patterns first, generic digit runs last.
_PATTERNS = [
    ("email", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", _F)),
    ("pan", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b", _F)),
    # "my otp is 482913" / "482913 is my otp"
    ("otp", re.compile(
        r"\b(?:otp|one[\s-]?time[\s-]?(?:password|pin|code))\b[^\d]{0,25}\d{4,8}(?!\d)"
        r"|(?<!\d)\d{4,8}(?!\d)\W+(?:\w+\W+){0,3}otp\b", _F)),
    ("phone", re.compile(r"(?<!\d)(?:\+?91[\s-]?|0)?[6-9]\d{4}[\s-]?\d{5}(?!\d)")),
    ("aadhaar", re.compile(r"(?<!\d)\d{4}[\s-]\d{4}[\s-]\d{4}(?!\d)|(?<!\d)\d{12}(?!\d)")),
    ("account_number", re.compile(
        r"\b(?:a/c|acct|account)\b[^\d]{0,25}\d[\d\s-]{4,}|(?<!\d)\d{9,18}(?!\d)", _F)),
]


def check_pii(text: str) -> Tuple[bool, Optional[str]]:
    """Return (True, kind) if the text looks like it contains PII, else (False, None)."""
    for kind, rx in _PATTERNS:
        if rx.search(text):
            return True, kind
    return False, None
