"""Tests for the Expiry Date FastAPI server endpoints."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from expiry.demo import get_demo_payload
from expiry.server import create_app


def test_server_full_analyze_approve_run_fix_flow(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr("expiry.sandbox.runner.docker_available", lambda: False)
    monkeypatch.setenv("ALLOW_UNSAFE_SUBPROCESS", "1")

    results_dir = tmp_path / "runs"
    sample_run = results_dir / "20280101T000000Z"
    sample_run.mkdir(parents=True)
    (sample_run / "summary.json").write_text(
        json.dumps(
            {
                "run_id": "20280101T000000Z",
                "mode": "mock",
                "tasks": ["add_months"],
                "samples": 1,
                "models": {},
            }
        ),
        encoding="utf-8",
    )

    app = create_app(
        results_dir=results_dir,
        reports_dir=tmp_path / "reports",
        cache_dir=tmp_path / "cache",
        audit_log_path=tmp_path / "audit.jsonl",
        llm_mode="mock",
    )
    client = TestClient(app)

    assert client.get("/api/health").status_code == 200
    demo = client.get("/api/demo").json()
    assert demo["entrypoint"] == get_demo_payload()["entrypoint"]

    # 1. Analyze (starts unapproved)
    analyze_resp = client.post(
        "/api/analyze",
        json={"code": demo["code"], "description": demo["description"]},
    )
    assert analyze_resp.status_code == 200
    proposal = analyze_resp.json()
    assert proposal["approved"] is False
    pid = proposal["proposal_id"]

    # 2. Running before approval is forbidden (403)
    unapproved_run = client.post(f"/api/proposals/{pid}/run")
    assert unapproved_run.status_code == 403

    # 3. Approve rules
    approve_resp = client.post(
        f"/api/proposals/{pid}/approve",
        json={
            "invariants": [{"name": name, "params": {}} for name in demo["invariants"]],
            "risky_dates": demo["risky_dates"],
            "args": demo["args"],
            "kwargs": {},
            "tz_invariant": True,
            "approved_by": "tester",
        },
    )
    assert approve_resp.status_code == 200
    assert approve_resp.json()["approved"] is True

    # 4. Run scan + oracles
    run_resp = client.post(f"/api/proposals/{pid}/run")
    assert run_resp.status_code == 200
    run_data = run_resp.json()
    assert run_data["passed"] is False
    assert len(run_data["failures"]) >= 1
    assert "python -m expiry replay" in run_data["failures"][0]["replay_command"]
    assert run_data["timeline"]["start"] == "2027-01-01"
    assert run_data["timeline"]["end"] == "2040-12-31"
    report_id = run_data["report_id"]

    # 5. Suggest fix
    fix_resp = client.post(f"/api/reports/{report_id}/fix", json={})
    assert fix_resp.status_code == 200
    fix_data = fix_resp.json()
    assert fix_data["approved"] is False
    assert "diff" in fix_data
    fix_id = fix_data["fix_id"]

    # 6. Approve fix
    approve_fix_resp = client.post(
        f"/api/fixes/{fix_id}/approve",
        json={"approved_by": "tester"},
    )
    assert approve_fix_resp.status_code == 200
    assert approve_fix_resp.json()["approved"] is True

    # 7. Results endpoint reads results/runs/
    results_resp = client.get("/api/results")
    assert results_resp.status_code == 200
    assert len(results_resp.json()["runs"]) == 1
