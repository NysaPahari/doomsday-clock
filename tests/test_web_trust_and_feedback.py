"""Tests for Trust panel metadata, plain-language confidence labels, and feedback.jsonl."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from expiry.demo import DEMO_CACHE_DIR
from expiry.safety import AuditLogger
from expiry.server import create_app


def test_run_returns_trust_panel_and_confidence_label(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr("expiry.sandbox.runner.docker_available", lambda: False)
    monkeypatch.setenv("ALLOW_UNSAFE_SUBPROCESS", "1")

    feedback_file = tmp_path / "feedback.jsonl"
    audit_file = tmp_path / "audit.jsonl"
    app = create_app(
        results_dir=tmp_path / "runs",
        reports_dir=tmp_path / "reports",
        cache_dir=DEMO_CACHE_DIR,
        audit_log_path=audit_file,
        feedback_log_path=feedback_file,
        llm_mode="replay",
    )
    client = TestClient(app)
    demo = client.get("/api/demo").json()

    # Analyze (never auto-approved)
    prop = client.post(
        "/api/analyze",
        json={"code": demo["code"], "description": demo["description"]},
    ).json()
    assert prop["approved"] is False

    # Running before approval must fail with 403
    denied = client.post(f"/api/proposals/{prop['proposal_id']}/run")
    assert denied.status_code == 403

    # Approve and run
    client.post(
        f"/api/proposals/{prop['proposal_id']}/approve",
        json={
            "invariants": prop["invariants"],
            "risky_dates": prop["risky_dates"],
            "args": prop["args"],
            "kwargs": {},
            "tz_invariant": True,
            "approved_by": "reviewer",
        },
    )
    run_resp = client.post(f"/api/proposals/{prop['proposal_id']}/run").json()
    assert run_resp["verdict_status"] == "failure_proven"
    assert run_resp["confidence_label"] == "Failure proven (replay it yourself)"

    trust = run_resp["trust"]
    assert trust["what_was_tested"]
    assert trust["what_was_not_tested"]
    assert trust["where_ai_was_involved"]
    assert trust["what_was_measured_by_code"]

    # Report a wrong result -> saved to feedback.jsonl with secrets scrubbed + audited
    fb = client.post(
        "/api/feedback",
        json={
            "report_id": run_resp["report_id"],
            "verdict_status": run_resp["verdict_status"],
            "reason": "Date seemed off; my key is sk-proj-1234567890abcdef1234567890",
        },
    )
    assert fb.status_code == 200
    assert fb.json()["saved"] is True
    lines = feedback_file.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    entry = json.loads(lines[0])
    assert entry["report_id"] == run_resp["report_id"]
    assert "sk-proj-" not in entry["reason"]

    events = AuditLogger(audit_file).read_all()
    assert any(e.event_type == "wrong_result_reported" for e in events)
