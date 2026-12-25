"""Tests for benchmark repair success rate and Wilson intervals."""

from __future__ import annotations

from pathlib import Path

import pytest

from expiry.bench import aggregate_records, render_summary_markdown, run_benchmark
from expiry.oracles import OracleReport
from expiry.runner import EvaluationRecord
from expiry.tasks import get_task


def test_aggregate_records_computes_repair_success_rate_and_ci() -> None:
    records = [
        EvaluationRecord(
            task_id="t1",
            model="m1",
            provider="mock",
            sample_index=0,
            cache_key="k1",
            mode="mock",
            code="def f(): pass",
            passed=False,
            failed_oracles=["B"],
            earliest_failing_date="2028-02-29T12:00:00+00:00",
            repair_attempted=True,
            repair_succeeded=True,
            report=OracleReport(task_id="t1", passed=False),
        ),
        EvaluationRecord(
            task_id="t2",
            model="m1",
            provider="mock",
            sample_index=0,
            cache_key="k2",
            mode="mock",
            code="def g(): pass",
            passed=False,
            failed_oracles=["A"],
            earliest_failing_date="2029-01-01T12:00:00+00:00",
            repair_attempted=True,
            repair_succeeded=False,
            report=OracleReport(task_id="t2", passed=False),
        ),
    ]
    summary = aggregate_records(
        records,
        run_id="repair-run",
        mode="mock",
        task_ids=["t1", "t2"],
        samples=1,
    )
    rs = summary.models["m1"].repair_success_rate
    assert rs.count == 1
    assert rs.total == 2
    assert rs.rate == 0.5
    assert rs.ci_95[0] < 0.5 < rs.ci_95[1]

    md = render_summary_markdown(summary)
    assert "Repair Success (95% Wilson CI)" in md
    assert "1/2 50.0%" in md


def test_run_benchmark_with_repair_flag_mock_mode(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr("expiry.sandbox.runner.docker_available", lambda: False)
    monkeypatch.setenv("ALLOW_UNSAFE_SUBPROCESS", "1")

    task = get_task("trial_expiry")
    out_dir, summary = run_benchmark(
        models=["mock:repair-test"],
        samples=1,
        tasks=[task],
        mode="mock",
        out_dir=tmp_path / "run",
        cache_dir=tmp_path / "cache",
        repair=True,
    )
    assert (out_dir / "summary.json").is_file()
    ms = summary.models["repair-test"]
    assert ms.repair_success_rate.total == 1
