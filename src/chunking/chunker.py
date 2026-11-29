"""Phase 2: section-aware chunking of the cleaned pages."""
from __future__ import annotations

import re
from typing import Dict, List

from src.chunking.sections import (
    AMC_FACT_PREFIX, AMC_SECTIONS, MAX_TOKENS, OVERLAP_TOKENS,
    SCHEME_NARRATIVE_PREFIXES, SCHEME_SECTIONS,
)


def est_tokens(text: str) -> int:
    return int(len(text.split()) * 1.3)


def split_long(text: str, max_tokens: int = MAX_TOKENS, overlap: int = OVERLAP_TOKENS) -> List[str]:
    """Split on sentence boundaries; carry ~`overlap` tokens into the next piece."""
    if est_tokens(text) <= max_tokens:
        return [text]
    sentences = re.split(r"(?<=[.!?])\s+", text)
    pieces: List[str] = []
    cur: List[str] = []
    for s in sentences:
        if cur and est_tokens(" ".join(cur + [s])) > max_tokens:
            pieces.append(" ".join(cur))
            tail: List[str] = []
            for prev in reversed(cur):  # overlap: trailing sentences up to ~overlap tokens
                if est_tokens(" ".join([prev] + tail)) > overlap:
                    break
                tail.insert(0, prev)
            cur = tail
        cur.append(s)
    if cur:
        pieces.append(" ".join(cur))
    return pieces


def _narrative(doc: dict) -> List[str]:
    lines = [ln.strip() for ln in doc["text"].split("\n") if ln.strip()]
    if doc["page_type"] == "amc":
        return [ln for ln in lines if not ln.startswith(AMC_FACT_PREFIX)]
    return [ln for ln in lines if ln.startswith(SCHEME_NARRATIVE_PREFIXES)]


def build_chunks(doc: dict, slug: str) -> List[Dict]:
    """Turn one cleaned page into chunk dicts: {id, text, metadata}."""
    meta_base = {
        "source_url": doc["source_url"],
        "scheme": doc["scheme"],
        "page_type": doc["page_type"],
        "fetched_at": doc["fetched_at"],
    }
    prefix = doc["scheme"]
    sections = AMC_SECTIONS if doc["page_type"] == "amc" else SCHEME_SECTIONS
    out: List[Dict] = []

    def emit(section: str, head: str, body: str) -> None:
        # Split the body only, then re-attach the head to every piece so each
        # chunk stays self-describing. Reserve room for the head in the cap.
        room = MAX_TOKENS - est_tokens(head) - 1
        for n, piece in enumerate(split_long(body, max_tokens=room)):
            out.append({
                "id": f"{slug}::{section}::{n}",
                "text": f"{head} {piece}",
                "metadata": {**meta_base, "section": section},
            })

    for section, (heading, fields) in sections.items():
        rows = [(label, doc["facts"][key]) for key, label in fields if doc["facts"].get(key)]
        if rows:
            body = " ".join(f"{label}: {value}." for label, value in rows)
            emit(section, f"{prefix} - {heading}.", body)

    narrative = _narrative(doc)
    if narrative:
        emit("general", f"{prefix} - About.", " ".join(narrative))
    return out
