"""Accessibility and static-serving checks for the vanilla web frontend."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from expiry.server import create_app

WEB_DIR = Path("expiry") / "web"


def test_web_pages_and_assets_served() -> None:
    client = TestClient(create_app())

    index_resp = client.get("/")
    assert index_resp.status_code == 200
    html = index_resp.text
    assert 'class="skip-link"' in html
    assert 'role="banner"' in html
    assert 'id="main-content"' in html
    assert 'role="status"' in html
    assert 'aria-live="polite"' in html
    assert 'aria-label="Primary navigation"' in html
    assert 'aria-label="Unified code diff"' in html
    assert 'aria-describedby="args-help"' in html

    results_resp = client.get("/results")
    assert results_resp.status_code == 200
    assert 'role="status"' in results_resp.text
    assert 'aria-live="polite"' in results_resp.text

    css_resp = client.get("/static/styles.css")
    assert css_resp.status_code == 200
    assert ":focus-visible" in css_resp.text
    assert "prefers-reduced-motion" in css_resp.text


def test_status_indicators_include_text_and_icon() -> None:
    index_html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
    app_js = (WEB_DIR / "app.js").read_text(encoding="utf-8")
    results_js = (WEB_DIR / "results.js").read_text(encoding="utf-8")

    # Every status badge uses aria-hidden icon paired with visible text.
    assert 'aria-hidden="true"' in index_html
    assert "Recorded demo" in index_html
    assert "Awaiting Approval" in index_html
    assert '"Live"' in app_js
    assert '"Recorded demo"' in app_js
    assert "Passed Original" in app_js
    assert "Failed · Oracle" in app_js
    assert "Clean" in results_js
    assert "ArrowRight" in app_js
