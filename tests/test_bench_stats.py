"""Unit tests for benchmark aggregation, Wilson intervals, and CLI parsing."""

from __future__ import annotations

import pytest

from expiry.bench import (
    aggregate_records,
    median_iso_date,
    parse_models_arg,
    render_summary_markdown,
    resolve_tasks,
    wilson_interval,
)
from expiry.oracles import OracleReport
from expiry.runner import EvaluationRecord


def test_wilson_interval_bounds() -> None:
    assert wilson_interval(0, 0) == (0.0, 0.0)
    lo, hi = wilson_interval(5, 10)
    assert 0.2 <= lo < 0.5 < hi <= 0.8
    lo_zero, hi_zero = wilson_interval(0, 20)
    assert lo_zero == 0.0
    assert 0.0 < hi_zero < 0.25


def test_median_iso_date() -> None:
    assert median_iso_date([]) is None
    assert (
        median_iso_date(
            [
                "2030-01-01T00:00:00+00:00",
                "2028-02-29T00:00:00+00:00",
                "2029-01-01T00:00:00+00:00",
            ]
        )
        == "2029-01-01T00:00:00+00:00"
    )


def test_aggregate_records_and_markdown() -> None:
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
            failed_oracles=["B", "C"],
            earliest_failing_date="2028-02-29T12:00:00+00:00",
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
            passed=True,
            failed_oracles=[],
            earliest_failing_date=None,
            report=OracleReport(task_id="t2", passed=True),
        ),
    ]
    summary = aggregate_records(
        records,
        run_id="run-1",
        mode="mock",
        task_ids=["t1", "t2"],
        samples=1,
    )
    ms = summary.models["m1"]
    assert ms.failed_runs == 1
    assert ms.total_runs == 2
    assert ms.failure_rate.rate == 0.5
    assert ms.oracle_breakdown["B"].count == 1
    assert ms.oracle_breakdown["C"].count == 1
    assert ms.median_earliest_failing_date == "2028-02-29T12:00:00+00:00"

    md = render_summary_markdown(summary)
    assert "95% Wilson CI" in md
    assert "2028-02-29T12:00:00+00:00" in md


def test_resolve_tasks_smoke_and_parse_models() -> None:
    smoke_tasks = resolve_tasks("all", smoke=True)
    assert len(smoke_tasks) == 2
    assert parse_models_arg("anthropic, openai") == ["anthropic", "openai"]
    with pytest.raises(ValueError, match="At least one model"):
        parse_models_arg(" , ")
