"""Phase 6 tests: Groq client behaviour with a mocked SDK client."""
from types import SimpleNamespace
from unittest import mock

import groq
import httpx
import pytest

from src.generation import llm


def _resp(text):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))])


def _http_err(cls, status):
    req = httpx.Request("POST", "http://test")
    return cls("boom", response=httpx.Response(status, request=req), body=None)


def _client(*side_effects):
    c = mock.Mock()
    c.chat.completions.create.side_effect = list(side_effects)
    return c


def test_missing_key_raises(monkeypatch):
    monkeypatch.setattr(llm, "_client", None)
    monkeypatch.setattr(type(llm.settings), "groq_api_key", property(lambda self: ""))
    with pytest.raises(llm.LLMError):
        llm.complete("s", "u")


def test_think_blocks_are_stripped(monkeypatch):
    monkeypatch.setattr(llm, "_get_client", lambda: _client(_resp("<think>hmm</think>0.73%.")))
    assert llm.complete("s", "u") == "0.73%."


def test_empty_output_raises(monkeypatch):
    monkeypatch.setattr(llm, "_get_client", lambda: _client(_resp("<think>only thinking")))
    with pytest.raises(llm.LLMError):
        llm.complete("s", "u")


def test_retries_once_on_server_error(monkeypatch):
    c = _client(_http_err(groq.InternalServerError, 500), _resp("ok"))
    monkeypatch.setattr(llm, "_get_client", lambda: c)
    assert llm.complete("s", "u") == "ok"
    assert c.chat.completions.create.call_count == 2


def test_auth_error_is_not_retried(monkeypatch):
    c = _client(_http_err(groq.AuthenticationError, 401))
    monkeypatch.setattr(llm, "_get_client", lambda: c)
    with pytest.raises(llm.LLMError):
        llm.complete("s", "u")
    assert c.chat.completions.create.call_count == 1


def test_gives_up_after_one_retry(monkeypatch):
    c = _client(_http_err(groq.InternalServerError, 503), _http_err(groq.InternalServerError, 503))
    monkeypatch.setattr(llm, "_get_client", lambda: c)
    with pytest.raises(llm.LLMError):
        llm.complete("s", "u")
    assert c.chat.completions.create.call_count == 2


def _rate_limit(message="Rate limit reached. Please try again in 274.285714ms.", headers=None):
    req = httpx.Request("POST", "http://test")
    return groq.RateLimitError(message, response=httpx.Response(429, request=req, headers=headers or {}), body=None)


def test_rate_limit_waits_then_succeeds(monkeypatch):
    sleeps = []
    monkeypatch.setattr(llm.time, "sleep", sleeps.append)
    c = _client(_rate_limit(), _rate_limit(), _resp("ok"))
    monkeypatch.setattr(llm, "_get_client", lambda: c)
    assert llm.complete("s", "u") == "ok"
    assert c.chat.completions.create.call_count == 3
    assert sleeps == [pytest.approx(0.274285714)] * 2


def test_rate_limit_gives_up_after_max_waits(monkeypatch):
    monkeypatch.setattr(llm.time, "sleep", lambda s: None)
    c = _client(*[_rate_limit() for _ in range(llm.MAX_RATE_LIMIT_WAITS + 1)])
    monkeypatch.setattr(llm, "_get_client", lambda: c)
    with pytest.raises(llm.LLMError, match="rate limit"):
        llm.complete("s", "u")
    assert c.chat.completions.create.call_count == llm.MAX_RATE_LIMIT_WAITS + 1


def test_retry_after_header_wins_and_is_clamped():
    assert llm._retry_after(_rate_limit(headers={"retry-after": "2"})) == 2.0
    assert llm._retry_after(_rate_limit(headers={"retry-after": "999"})) == 10.0
    assert llm._retry_after(_rate_limit(message="Please try again in 3s.")) == 3.0
    assert llm._retry_after(_rate_limit(message="no hint here")) == 1.0
    assert llm._retry_after(_rate_limit(message="try again in 5ms")) == 0.2


def test_configured_model_is_used(monkeypatch):
    c = _client(_resp("ok"))
    monkeypatch.setattr(llm, "_get_client", lambda: c)
    llm.complete("s", "u")
    assert c.chat.completions.create.call_args.kwargs["model"] == llm.settings.llm.model


def test_llm_classify_valid_label(monkeypatch):
    monkeypatch.setattr(llm, "complete", lambda *a, **k: "Advice.")
    assert llm.llm_classify("x") == "advice"


def test_llm_classify_falls_back_to_factual(monkeypatch):
    monkeypatch.setattr(llm, "complete", lambda *a, **k: "banana")
    assert llm.llm_classify("x") == "factual"

    def boom(*a, **k):
        raise llm.LLMError("down")

    monkeypatch.setattr(llm, "complete", boom)
    assert llm.llm_classify("x") == "factual"
