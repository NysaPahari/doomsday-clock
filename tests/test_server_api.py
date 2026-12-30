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


def test_server_live_mode_uses_expiry_helper_model_and_returns_400_on_config_error(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from expiry.llm import LLMConfigurationError, MockLLMProvider

    monkeypatch.setenv("EXPIRY_HELPER_MODEL", "gemini-3.5-flash-lite")

    app = create_app(
        results_dir=tmp_path / "runs",
        reports_dir=tmp_path / "reports",
        cache_dir=tmp_path / "cache",
        audit_log_path=tmp_path / "audit.jsonl",
        llm_mode="live",
    )
    client = TestClient(app)

    health = client.get("/api/health")
    assert health.status_code == 200
    health_data = health.json()
    assert health_data["response_source"] == "live"
    assert health_data["default_model"] == "gemini-3.5-flash-lite"

    seen_specs: list[str] = []

    def fake_build_provider(model_spec: str) -> MockLLMProvider:
        seen_specs.append(model_spec)
        return MockLLMProvider(model="gemini-3.5-flash-lite")

    monkeypatch.setattr("expiry.server.app.build_provider", fake_build_provider)
    analyze_resp = client.post(
        "/api/analyze",
        json={"code": "def sample(x: int) -> int:\n    return x\n", "description": "test"},
    )
    assert analyze_resp.status_code == 200
    assert seen_specs == ["gemini-3.5-flash-lite"]

    def failing_build_provider(model_spec: str) -> MockLLMProvider:
        raise LLMConfigurationError("OPENAI_API_KEY is not set")

    monkeypatch.setattr("expiry.server.app.build_provider", failing_build_provider)
    err_resp = client.post(
        "/api/analyze",
        json={"code": "def sample(x: int) -> int:\n    return x\n", "description": "test"},
    )
    assert err_resp.status_code == 400
    assert "OPENAI_API_KEY is not set" in err_resp.json()["detail"]
