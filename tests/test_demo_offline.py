"""Offline reproducibility tests for the built-in demo example in replay mode."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from expiry.demo import DEMO_CACHE_DIR
from expiry.server import create_app


def test_offline_demo_reproducible_in_replay_mode(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr("expiry.sandbox.runner.docker_available", lambda: False)
    monkeypatch.setenv("ALLOW_UNSAFE_SUBPROCESS", "1")

    assert DEMO_CACHE_DIR.is_dir(), "demo_cache/ must exist with pre-recorded responses"

    app = create_app(
        results_dir=tmp_path / "runs",
        reports_dir=tmp_path / "reports",
        cache_dir=DEMO_CACHE_DIR,
        audit_log_path=tmp_path / "audit.jsonl",
        llm_mode="replay",
    )
    client = TestClient(app)

    demo = client.get("/api/demo").json()

    # 1. Analyze strictly from pre-recorded replay cache
    proposal = client.post(
        "/api/analyze",
        json={"code": demo["code"], "description": demo["description"]},
    ).json()
    assert proposal["approved"] is False
    assert proposal["entrypoint"] == "add_months"
    pid = proposal["proposal_id"]

    # 2. Approve proposed rules
    approve_resp = client.post(
        f"/api/proposals/{pid}/approve",
        json={
            "invariants": proposal["invariants"],
            "risky_dates": proposal["risky_dates"],
            "args": proposal["args"],
            "kwargs": {},
            "tz_invariant": True,
            "approved_by": "demo-user",
        },
    )
    assert approve_resp.status_code == 200

    # 3. Run scan + oracles (explainer hits replay cache)
    run_resp = client.post(f"/api/proposals/{pid}/run")
    assert run_resp.status_code == 200, run_resp.text
    run_data = run_resp.json()
    assert run_data["passed"] is False
    assert len(run_data["failures"]) >= 1
    assert "timedelta(days=30 * months)" in run_data["failures"][0]["impact"]

    # 4. Suggest fix (fixer hits replay cache and passes both original & held-out dates)
    fix_resp = client.post(f"/api/reports/{run_data['report_id']}/fix", json={})
    assert fix_resp.status_code == 200, fix_resp.text
    fix_data = fix_resp.json()
    assert fix_data["passed_original"] is True
    assert fix_data["passed_held_out"] is True
    assert fix_data["repair_succeeded"] is True
    assert fix_data["approved"] is False

    # 5. Approve fix
    approve_fix = client.post(
        f"/api/fixes/{fix_data['fix_id']}/approve",
        json={"approved_by": "demo-user"},
    )
    assert approve_fix.status_code == 200
    assert approve_fix.json()["approved"] is True

    # 6. Re-analyze the applied fixed code offline in replay mode and verify 0 failures
    reanalyze_resp = client.post(
        "/api/analyze",
        json={"code": fix_data["proposed_code"], "description": demo["description"]},
    )
    assert reanalyze_resp.status_code == 200, reanalyze_resp.text
    fixed_proposal = reanalyze_resp.json()
    fixed_pid = fixed_proposal["proposal_id"]

    fixed_approve = client.post(
        f"/api/proposals/{fixed_pid}/approve",
        json={
            "invariants": fixed_proposal["invariants"],
            "risky_dates": fixed_proposal["risky_dates"],
            "args": fixed_proposal["args"],
            "kwargs": {},
            "tz_invariant": True,
            "approved_by": "demo-user",
        },
    )
    assert fixed_approve.status_code == 200

    fixed_run = client.post(f"/api/proposals/{fixed_pid}/run")
    assert fixed_run.status_code == 200, fixed_run.text
    fixed_run_data = fixed_run.json()
    assert fixed_run_data["passed"] is True
    # Oracle E still emits a non-failing static warning for the default date '2028-01-31'.
    assert fixed_run_data["verdict_status"] == "warning"
    assert fixed_run_data["failures"] == []


def test_web_app_preserves_raw_code_and_returns_400_on_replay_cache_miss(
    tmp_path: Path,
) -> None:
    app_js = Path("expiry/web/app.js").read_text(encoding="utf-8")
    assert "const rawCode = els.codeInput.value;" in app_js
    assert "code: rawCode," in app_js

    app = create_app(
        results_dir=tmp_path / "runs",
        reports_dir=tmp_path / "reports",
        cache_dir=DEMO_CACHE_DIR,
        audit_log_path=tmp_path / "audit.jsonl",
        llm_mode="replay",
    )
    client = TestClient(app)
    # Trimmed or CRLF-normalized demo code should still hit the pre-recorded demo cache
    demo = client.get("/api/demo").json()
    trimmed_resp = client.post(
        "/api/analyze",
        json={"code": demo["code"].strip(), "description": demo["description"]},
    )
    assert trimmed_resp.status_code == 200
    assert trimmed_resp.json()["entrypoint"] == "add_months"

    resp = client.post(
        "/api/analyze",
        json={"code": "def uncached_fn(): return 1", "description": "not cached"},
    )
    assert resp.status_code == 400
    assert "not in cache" in resp.json()["detail"].lower()


def test_offline_demo_extra_oracle_c_checkboxes_succeed_with_template_fallback(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr("expiry.sandbox.runner.docker_available", lambda: False)
    monkeypatch.setenv("ALLOW_UNSAFE_SUBPROCESS", "1")

    app = create_app(
        results_dir=tmp_path / "runs",
        reports_dir=tmp_path / "reports",
        cache_dir=DEMO_CACHE_DIR,
        audit_log_path=tmp_path / "audit.jsonl",
        llm_mode="replay",
    )
    client = TestClient(app)

    demo = client.get("/api/demo").json()
    proposal = client.post(
        "/api/analyze",
        json={"code": demo["code"], "description": demo["description"]},
    ).json()
    pid = proposal["proposal_id"]

    # Add extra Oracle C checkboxes (including tz_aware_iso_datetime and parameterless in_range)
    extra_invariants = [
        *proposal["invariants"],
        {"name": "tz_aware_iso_datetime", "params": {}},
        {"name": "in_range", "params": {}},
    ]
    approve_resp = client.post(
        f"/api/proposals/{pid}/approve",
        json={
            "invariants": extra_invariants,
            "risky_dates": proposal["risky_dates"],
            "args": proposal["args"],
            "kwargs": {},
            "tz_invariant": True,
            "approved_by": "demo-user",
        },
    )
    assert approve_resp.status_code == 200

    run_resp = client.post(f"/api/proposals/{pid}/run")
    assert run_resp.status_code == 200, run_resp.text
    run_data = run_resp.json()
    assert run_data["passed"] is False
    tz_cards = [f for f in run_data["failures"] if "tz_aware_iso_datetime" in f["message"]]
    assert len(tz_cards) >= 1
    assert tz_cards[0]["impact"].strip()
    assert "add_months" in tz_cards[0]["impact"]


def test_recorded_demo_badge_links_to_video_route(tmp_path: Path) -> None:
    index_html = Path("expiry/web/index.html").read_text(encoding="utf-8")
    assert 'id="mode-source-badge"' in index_html
    assert 'href="/demo-video"' in index_html

    # When local demo video is missing
    app_missing = create_app(
        results_dir=tmp_path / "runs_missing",
        reports_dir=tmp_path / "reports_missing",
        cache_dir=DEMO_CACHE_DIR,
        audit_log_path=tmp_path / "audit_missing.jsonl",
        demo_video_path=tmp_path / "does_not_exist.mp4",
        llm_mode="replay",
    )
    client_missing = TestClient(app_missing)
    assert client_missing.get("/api/demo-video").status_code == 404
    page_missing = client_missing.get("/demo-video")
    assert page_missing.status_code == 200
    assert "not present locally" in page_missing.text.lower()

    # When local demo video is present
    fake_video = tmp_path / "demo.mp4"
    fake_video.write_bytes(b"\x00\x00\x00\x18ftypmp42")
    app_present = create_app(
        results_dir=tmp_path / "runs_present",
        reports_dir=tmp_path / "reports_present",
        cache_dir=DEMO_CACHE_DIR,
        audit_log_path=tmp_path / "audit_present.jsonl",
        demo_video_path=fake_video,
        llm_mode="replay",
    )
    client_present = TestClient(app_present)
    vid_resp = client_present.get("/api/demo-video")
    assert vid_resp.status_code == 200
    assert vid_resp.headers["content-type"].startswith("video/mp4")
    page_present = client_present.get("/demo-video")
    assert page_present.status_code == 200
    assert "<video" in page_present.text
    assert "/api/demo-video" in page_present.text
