"""Phase 6: the full query pipeline.

PII guard -> intent -> retrieval -> generation -> validation -> citation + date.
Returns {answer, source_url, last_updated, type}; type is one of
answer | refusal | not_found | pii_blocked | clarify.
"""
from __future__ import annotations

import logging
import re
import sys
from typing import Optional

from src.generation import templates, validators
from src.generation.guards import check_pii
from src.generation.intent import classify
from src.generation.llm import LLMError, complete, llm_classify
from src.generation.prompts import (
    NOT_IN_CONTEXT, STRICT_SUFFIX, SYSTEM_PROMPT, build_user_prompt,
)
from src.retrieval.retriever import RetrievalResult, retrieve

MAX_SENTENCES = 3

# Reason codes only - never the user's text - so this is safe to log (no PII).
log = logging.getLogger("faq.pipeline")


def _with_date(resp: dict, last_updated: Optional[str] = None) -> dict:
    resp.setdefault("last_updated", last_updated)
    return resp


MAX_GENERAL_CONTEXT_CHARS = 500  # long "About" chunks are trimmed to keep prompts (and token use) small
_STOP = {
    "what", "whats", "is", "the", "of", "who", "are", "how", "do", "does", "i", "a", "an", "for",
    "to", "in", "and", "me", "my", "tell", "about", "give", "hdfc", "fund", "funds", "mutual", "scheme",
}


def _context_texts(result: RetrievalResult) -> list:
    texts = []
    for c in result.chunks:
        t = c.text
        if c.metadata.get("section") == "general" and len(t) > MAX_GENERAL_CONTEXT_CHARS:
            t = t[:MAX_GENERAL_CONTEXT_CHARS].rsplit(" ", 1)[0] + " ..."
        texts.append(t)
    return texts


def _best_sentences(text: str, query: str, n: int = MAX_SENTENCES) -> str:
    """The chunk's heading sentence plus the sentences that best match the question."""
    sents = validators.split_sentences(text)
    if len(sents) <= n:
        return " ".join(sents)
    head, rest = sents[0], sents[1:]
    q = {w for w in re.findall(r"[a-z0-9]+", query.lower()) if w not in _STOP and len(w) > 1}

    def overlap(s: str) -> int:
        return len(q & set(re.findall(r"[a-z0-9]+", s.lower())))

    best = sorted(range(len(rest)), key=lambda i: (-overlap(rest[i]), i))[: n - 1]
    return " ".join([head] + [rest[i] for i in sorted(best)])


def _fallback_answer(result: RetrievalResult, query: str = "") -> dict:
    """LLM unavailable or validators failed twice: quote the most relevant lines of the top chunk."""
    top = result.chunks[0]
    return {
        "answer": _best_sentences(top.text, query),
        "source_url": top.metadata["source_url"],
        "last_updated": top.metadata["fetched_at"][:10],
        "type": "answer",
    }


def _generate(query: str, result: RetrievalResult) -> Optional[str]:
    """Return a validated answer text, NOT_IN_CONTEXT, or None if it cannot be validated."""
    user = build_user_prompt(query, _context_texts(result))
    for system in (SYSTEM_PROMPT, SYSTEM_PROMPT + STRICT_SUFFIX):  # second pass is stricter
        raw = complete(system, user)
        if NOT_IN_CONTEXT in raw:
            return NOT_IN_CONTEXT
        text = validators.clean_markdown(validators.strip_urls(raw))
        if not text or validators.violates_policy(text):
            continue
        if validators.count_sentences(text) > MAX_SENTENCES:
            text = validators.truncate_sentences(text, MAX_SENTENCES)
        return text
    return None


def answer(message: str) -> dict:
    message = (message or "").strip()

    # 1. PII guard - before retrieval or any LLM call.
    if check_pii(message)[0]:
        return _with_date(templates.pii_response())

    # 2. Intent - refusals never reach retrieval or the answering LLM.
    intent = classify(message, llm_fallback=llm_classify)
    refusal = templates.refusal_for(intent, message)
    if refusal:
        return _with_date(refusal)

    # 3. Retrieval.
    result = retrieve(message)
    if not result.found:
        log.info("not_found: retrieval_below_threshold best=%.3f", result.best_score)
        return _with_date(templates.not_found_response(templates.link_for(message)))
    if result.ambiguous:
        return _with_date(templates.need_scheme_response())

    # 4-5. Generate + validate; fall back to the top chunk on any failure.
    try:
        text = _generate(message, result)
    except LLMError as err:
        log.info("fallback: llm_error (%s)", str(err)[:80])
        return _fallback_answer(result, message)
    if text is None:
        log.info("fallback: validation_failed_twice")
        return _fallback_answer(result, message)
    if text == NOT_IN_CONTEXT:
        log.info("not_found: llm_said_not_in_context top_chunk=%s score=%.3f",
                 result.chunks[0].id, result.best_score)
        return _with_date(templates.not_found_response(result.top_url))

    # 6. Citation and date come from chunk metadata, never from the LLM.
    top = result.chunks[0]
    return {
        "answer": text,
        "source_url": top.metadata["source_url"],
        "last_updated": top.metadata["fetched_at"][:10],
        "type": "answer",
    }


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        print('Usage: python -m src.generation.pipeline "your question"')
        return 1
    r = answer(" ".join(argv))
    print(f"[{r['type']}] {r['answer']}")
    print(f"Source: {r['source_url']}")
    print(f"Last updated from sources: {r['last_updated']}")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
