"""Phase 4: detect which scheme (or the AMC page) a query is about."""
from __future__ import annotations

import re
from typing import Optional

from src.config import settings

# alias regex -> page slug (slugs come from config.yaml)
_SCHEME_ALIASES = {
    "hdfc-large-cap": r"\blarge[\s-]?cap\b",
    "hdfc-flexi-cap": r"\bflexi[\s-]?cap\b|\bequity fund\b",
    "hdfc-elss": r"\belss\b|\btax[\s-]?saver\b",
    "hdfc-mid-cap": r"\bmid[\s-]?cap\b",
}
# Only ELSS has a lock-in, so a bare "lock-in" question points there - but only when
# no scheme is named explicitly ("lock-in of large cap" must stay on Large Cap).
_LOCK_IN = r"\block[\s-]?in\b"

_AMC_HINTS = (
    r"\bamc\b|\bfund house\b|\basset management\b|\bsponsors?\b|\btrustees?\b|"
    r"\bceo\b|\bcio\b|\bmanaging director\b|\bcompliance officer\b|\bhdfc mutual fund\b|"
    r"\bhdfc amc\b"
)
_STATEMENT_HINTS = r"\bstatements?\b|\bdownload\b|\bcapital[\s-]?gains?\b|\bcas\b"


def _slug_to_scheme() -> dict:
    return {p.slug: p.scheme for p in settings.pages}


def detect_scheme(query: str) -> Optional[str]:
    """Return the full scheme name if exactly one scheme is named, else None."""
    q = query.lower()
    hits = [slug for slug, rx in _SCHEME_ALIASES.items() if re.search(rx, q)]
    if not hits and re.search(_LOCK_IN, q):
        hits = ["hdfc-elss"]
    return _slug_to_scheme()[hits[0]] if len(hits) == 1 else None


def wants_amc_page(query: str) -> bool:
    """True for AMC-level or statement/download questions (served by the AMC page)."""
    q = query.lower()
    return bool(re.search(_STATEMENT_HINTS, q) or re.search(_AMC_HINTS, q))
