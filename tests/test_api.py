"""Phase 7 tests: API behaviour via FastAPI TestClient (LLM mocked, real index)."""
import logging

import pytest
from fastapi.testclient import TestClient

from src.api import main
from src.config import ALLOWED_URLS
from src.generation import pipeline


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app, raise_server_exceptions=False) as c:
        yield c


@pytest.fixture(autouse=True)
def _isolate(monkeypatch):
    main._hits.clear()
    monkeypatch.setattr(pipeline, "llm_classify", lambda t: "factual")
    monkeypatch.setattr(
        pipeline, "complete",
        lambda system, user, max_tokens=None: "The expense ratio of HDFC Mid Cap Fund Direct Growth is 0.73%.",
    )


def test_health_reports_index(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["chunks_indexed"] == 30
    assert body["status"] in ("ok", "degraded")


def test_health_unavailable_when_index_empty(client, monkeypatch):
    class Empty:
        def count(self):
            return 0

    monkeypatch.setattr("src.embedding.store.get_collection", lambda *a, **k: Empty())
    r = client.get("/health")
    assert r.status_code == 503 and r.json()["status"] == "unavailable"


def test_chat_factual(client):
    r = client.post("/chat", json={"message": "Expense ratio of HDFC Mid Cap Fund"})
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"answer", "source_url", "last_updated", "type"}
    assert body["type"] == "answer" and body["source_url"] in ALLOWED_URLS
    assert "0.73%" in body["answer"]


def test_chat_advice_is_refused(client):
    body = client.post("/chat", json={"message": "Should I buy HDFC Mid Cap?"}).json()
    assert body["type"] == "refusal" and body["source_url"] in ALLOWED_URLS


def test_chat_pii_is_blocked(client):
    body = client.post("/chat", json={"message": "My PAN is ABCDE1234F"}).json()
    assert body["type"] == "pii_blocked" and body["source_url"] is None


def test_message_over_500_chars_is_rejected(client):
    r = client.post("/chat", json={"message": "a" * 501})
    assert r.status_code == 422
    assert "aaaa" not in r.text  # user input is not echoed back


def test_empty_and_missing_message_rejected(client):
    assert client.post("/chat", json={"message": ""}).status_code == 422
    assert client.post("/chat", json={}).status_code == 422


def test_exactly_500_chars_is_accepted(client):
    assert client.post("/chat", json={"message": "a" * 500}).status_code == 200


def test_logs_never_contain_the_message(client, caplog):
    secret = "ABCDE1234F"
    with caplog.at_level(logging.DEBUG):
        client.post("/chat", json={"message": f"My PAN is {secret}, exit load of mid cap?"})
        client.post("/chat", json={"message": "x" * 600 + secret})  # validation failure path
    text = " ".join(r.getMessage() for r in caplog.records)
    assert secret not in text and "PAN" not in text and "exit load" not in text.lower()
    assert "/chat" in text  # but requests are still logged


def test_rate_limit(client, monkeypatch):
    monkeypatch.setattr(main, "RATE_LIMIT", 3)
    codes = [client.post("/chat", json={"message": "exit load of mid cap"}).status_code for _ in range(5)]
    assert codes == [200, 200, 200, 429, 429]


def test_unexpected_error_is_generic(client, monkeypatch):
    def boom(msg):
        raise RuntimeError("secret internal detail with 4111111111111111")

    monkeypatch.setattr(pipeline, "answer", boom)
    r = client.post("/chat", json={"message": "exit load of mid cap"})
    assert r.status_code == 500
    assert "secret" not in r.text and "4111" not in r.text


def test_cors_allows_localhost_only(client):
    ok = client.options("/chat", headers={"Origin": "http://localhost:3000",
                                          "Access-Control-Request-Method": "POST"})
    bad = client.options("/chat", headers={"Origin": "https://evil.example.com",
                                           "Access-Control-Request-Method": "POST"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:3000"
    assert "access-control-allow-origin" not in bad.headers
