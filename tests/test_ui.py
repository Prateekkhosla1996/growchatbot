"""Phase 8 tests: the static UI is served and meets the PRD FR-5 checklist (source-level)."""
import re

import pytest
from fastapi.testclient import TestClient

from src.api import main
from src.config import ROOT

UI = ROOT / "ui"


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as c:
        yield c


@pytest.fixture(scope="module")
def html():
    return (UI / "index.html").read_text(encoding="utf-8")


def test_ui_is_served_at_root(client):
    r = client.get("/")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    assert client.get("/styles.css").status_code == 200
    assert client.get("/app.js").status_code == 200


def test_api_routes_win_over_static_mount(client):
    assert client.get("/health").json()["chunks_indexed"] > 0


def test_welcome_line_present(html):
    assert "Ask me facts about HDFC Mutual Fund schemes" in html


def test_exactly_three_example_questions(html):
    examples = re.findall(r'<button[^>]*class="example"[^>]*>(.*?)</button>', html)
    assert len(examples) == 3
    assert any("expense ratio" in e.lower() for e in examples)
    assert any("lock-in" in e.lower() for e in examples)
    assert any("capital-gains statement" in e.lower() for e in examples)


def test_disclaimer_shown_in_header_and_under_input(html):
    assert html.count("Facts-only. No investment advice.") >= 2


def test_input_is_limited_to_500_chars(html):
    assert 'maxlength="500"' in html


def test_input_bar_is_pinned_below_the_conversation(html):
    assert html.index('id="chat"') < html.index('id="composer"')
    css = (UI / "styles.css").read_text(encoding="utf-8")
    assert "height: 100dvh" in css and "flex-direction: column" in css


def test_js_never_uses_innerhtml_or_browser_storage():
    js = (UI / "app.js").read_text(encoding="utf-8")
    code = re.sub(r"/\*.*?\*/|//[^\n]*", "", js, flags=re.DOTALL)  # ignore comments
    assert "innerHTML" not in code and "insertAdjacentHTML" not in code
    assert "localStorage" not in code and "sessionStorage" not in code
    assert "document.cookie" not in code


def test_external_links_open_safely():
    js = (UI / "app.js").read_text(encoding="utf-8")
    assert 'a.rel = "noopener noreferrer"' in js and 'a.target = "_blank"' in js


def test_ui_loads_no_remote_assets(html):
    assert not re.search(r'(?:src|href)="https?://', html)
