"""Automated accessibility, WCAG AA contrast, ARIA, keyboard, zoom, and i18n checks."""

from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from pathlib import Path

from fastapi.testclient import TestClient

from expiry.server import create_app

WEB_DIR = Path("expiry") / "web"
CSS_VAR_RE = re.compile(r"(--[a-z0-9-]+)\s*:\s*(#[0-9a-fA-F]{6})\s*;")


def _hex_to_rgb(hex_color: str) -> tuple[float, float, float]:
    h = hex_color.lstrip("#")
    return tuple(int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4))  # type: ignore[return-value]


def _relative_luminance(hex_color: str) -> float:
    def _channel(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = _hex_to_rgb(hex_color)
    return 0.2126 * _channel(r) + 0.7152 * _channel(g) + 0.0722 * _channel(b)


def contrast_ratio(fg_hex: str, bg_hex: str) -> float:
    l1 = _relative_luminance(fg_hex)
    l2 = _relative_luminance(bg_hex)
    lighter, darker = max(l1, l2), min(l1, l2)
    return (lighter + 0.05) / (darker + 0.05)


class _A11yHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.html_lang: str | None = None
        self.h1_count = 0
        self.has_skip_link = False
        self.has_banner = False
        self.has_main = False
        self.has_nav_with_label = False
        self.has_footer = False
        self.label_fors: set[str] = set()
        self.form_controls: list[tuple[str, dict[str, str | None]]] = []
        self.buttons: list[tuple[dict[str, str | None], str]] = []
        self._in_button = False
        self._current_btn_attrs: dict[str, str | None] = {}
        self._current_btn_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = dict(attrs)
        if tag == "html":
            self.html_lang = attr_map.get("lang")
        elif tag == "h1":
            self.h1_count += 1
        elif tag == "a" and attr_map.get("href") == "#main-content":
            self.has_skip_link = True
        elif tag == "header" and attr_map.get("role") == "banner":
            self.has_banner = True
        elif tag == "main" and attr_map.get("id") == "main-content":
            self.has_main = True
        elif tag == "nav" and attr_map.get("aria-label"):
            self.has_nav_with_label = True
        elif tag == "footer" and attr_map.get("role") == "contentinfo":
            self.has_footer = True
        elif tag == "label" and attr_map.get("for"):
            self.label_fors.add(attr_map["for"] or "")
        elif tag in {"input", "textarea", "select"}:
            self.form_controls.append((tag, attr_map))
        elif tag == "button":
            self._in_button = True
            self._current_btn_attrs = attr_map
            self._current_btn_text = []

    def handle_data(self, data: str) -> None:
        if self._in_button:
            self._current_btn_text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "button" and self._in_button:
            self.buttons.append((self._current_btn_attrs, "".join(self._current_btn_text).strip()))
            self._in_button = False


def test_wcag_aa_contrast_ratios() -> None:
    css = (WEB_DIR / "styles.css").read_text(encoding="utf-8")
    tokens = dict(CSS_VAR_RE.findall(css))

    pairs = [
        (tokens["--text"], tokens["--surface"]),
        (tokens["--text"], tokens["--bg"]),
        (tokens["--muted"], tokens["--surface"]),
        ("#ffffff", tokens["--primary"]),
        ("#ffffff", tokens["--primary-hover"]),
        (tokens["--secondary-text"], tokens["--secondary-bg"]),
        (tokens["--pass-text"], tokens["--pass-bg"]),
        (tokens["--fail-text"], tokens["--fail-bg"]),
        (tokens["--warn-text"], tokens["--warn-bg"]),
        (tokens["--pending-text"], tokens["--pending-bg"]),
        ("#ffffff", "#0f172a"),
        ("#e2e8f0", "#0f172a"),
    ]
    for fg, bg in pairs:
        ratio = contrast_ratio(fg, bg)
        assert ratio >= 4.5, f"Contrast {fg} on {bg} is {ratio:.2f}:1 (< 4.5:1 WCAG AA)"


def test_html_landmarks_aria_and_labels() -> None:
    for page_name in ("index.html", "results.html"):
        html = (WEB_DIR / page_name).read_text(encoding="utf-8")
        parser = _A11yHTMLParser()
        parser.feed(html)

        assert parser.html_lang == "en", f"{page_name} missing lang='en'"
        assert parser.h1_count == 1, f"{page_name} should have exactly one <h1>"
        assert parser.has_skip_link, f"{page_name} missing skip link to #main-content"
        assert parser.has_banner, f"{page_name} missing <header role='banner'>"
        assert parser.has_main, f"{page_name} missing <main id='main-content'>"
        assert parser.has_nav_with_label, f"{page_name} missing <nav aria-label=...>"
        assert parser.has_footer, f"{page_name} missing <footer role='contentinfo'>"

        for tag, attrs in parser.form_controls:
            ctrl_id = attrs.get("id")
            has_label = bool(ctrl_id and ctrl_id in parser.label_fors) or bool(
                attrs.get("aria-label")
            )
            assert has_label, f"{page_name} <{tag} id={ctrl_id!r}> missing associated label"

        for attrs, text in parser.buttons:
            assert text or attrs.get("aria-label"), f"{page_name} button missing accessible name"


def test_keyboard_focus_reduced_motion_and_200_zoom_css() -> None:
    css = (WEB_DIR / "styles.css").read_text(encoding="utf-8")
    js = (WEB_DIR / "app.js").read_text(encoding="utf-8")

    # Visible focus indicator
    assert ":focus-visible" in css
    assert "outline:" in css
    # Reduced motion support
    assert "@media (prefers-reduced-motion: reduce)" in css
    # High contrast support
    assert "@media (prefers-contrast: more)" in css
    # 200% zoom layout safety: nav wraps, grids use auto-fit/auto-fill, cards wrap long words
    assert "flex-wrap: wrap;" in css
    assert "overflow-wrap: break-word;" in css
    # Keyboard navigation on timeline markers
    assert "ArrowRight" in js and "ArrowLeft" in js


def test_strings_json_served_and_complete(tmp_path: Path) -> None:
    app = create_app(
        results_dir=tmp_path / "runs",
        reports_dir=tmp_path / "reports",
        cache_dir=tmp_path / "cache",
        audit_log_path=tmp_path / "audit.jsonl",
        llm_mode="mock",
    )
    client = TestClient(app)
    resp = client.get("/static/strings.json")
    assert resp.status_code == 200
    strings = json.loads(resp.text)

    required_keys = {
        "confidenceFailureProven",
        "confidenceWarning",
        "confidenceNoFailure",
        "confidenceInconclusive",
        "trustTested",
        "trustNotTested",
        "trustAiInvolved",
        "trustMeasuredByCode",
        "modeSimple",
        "modeAdvanced",
        "reportWrongBtn",
        "guideLabel",
        "guideMinimize",
        "guideExpand",
        "guideStep1Title",
        "guideStep2Title",
        "guideStep3Title",
        "guideStep4FailTitle",
        "guideStep4CleanTitle",
        "guideStep5Title",
        "guideStep6Title",
        "guideReplayCopiedMsg",
    }
    missing = required_keys - set(strings.keys())
    assert not missing, f"Missing keys in strings.json: {missing}"


def test_guided_next_step_popup_markup_and_accessibility() -> None:
    html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
    css = (WEB_DIR / "styles.css").read_text(encoding="utf-8")
    js = (WEB_DIR / "app.js").read_text(encoding="utf-8")

    # Accessible aside landmark and live region
    assert 'id="guide-popup"' in html
    assert 'role="complementary"' in html
    assert 'aria-live="polite"' in html
    assert 'id="guide-toggle-btn"' in html
    assert 'aria-expanded="true"' in html
    assert 'aria-controls="guide-body"' in html
    assert 'id="guide-action-btn"' in html

    # Fixed bottom-right positioning with collapse support
    assert ".guide-popup {" in css
    assert "position: fixed;" in css
    assert "right: 1.25rem;" in css
    assert "bottom: 1.25rem;" in css
    assert ".guide-popup.collapsed .guide-body" in css

    # Workflow state transitions wired in JS
    for stage in (
        "start",
        "demo_loaded",
        "approve_rules",
        "run_scan",
        "failures_found",
        "clean_result",
        "replay_copied",
        "approve_fix",
        "fix_applied",
    ):
        assert f"{stage}:" in js, f"Missing guide stage {stage!r} in app.js"
    assert "updateGuide" in js
