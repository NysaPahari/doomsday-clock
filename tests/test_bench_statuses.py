"""Unit tests for pass, fail, and generation_error benchmark statuses and INCOMPLETE warning."""

from __future__ import annotations

from expiry.bench import aggregate_records, render_summary_markdown, wilson_interval
from expiry.oracles import OracleReport
from expiry.runner import EvaluationRecord, ResultStatus


def _make_record(
    *,
    task_id: str,
    model: str,
    status: ResultStatus,
    failed_oracles: list[str] | None = None,
    earliest_date: str | None = None,
    repair_attempted: bool = False,
    repair_succeeded: bool | None = None,
) -> EvaluationRecord:
    is_pass = status == "pass"
    is_gen_err = status == "generation_error"
    return EvaluationRecord(
        task_id=task_id,
        model=model,
        provider="mock",
        sample_index=0,
        cache_key=f"{model}-{task_id}",
        cached=False,
        mode="mock",
        code="" if is_gen_err else "def f(): return 1\n",
        status=status,
        passed=is_pass,
        failed_oracles=failed_oracles or [],
        earliest_failing_date=earliest_date,
        generation_error="HTTP 429 quota exceeded" if is_gen_err else None,
        repair_attempted=repair_attempted,
        repair_succeeded=repair_succeeded,
        report=OracleReport(task_id=task_id, passed=is_pass),
    )


def test_generation_errors_never_counted_as_code_failures() -> None:
    records = [
        _make_record(task_id="t1", model="model-x", status="pass"),
        _make_record(task_id="t2", model="model-x", status="pass"),
        _make_record(
            task_id="t3",
            model="model-x",
            status="fail",
            failed_oracles=["B"],
            earliest_date="2028-03-12T08:00:00+00:00",
            repair_attempted=True,
            repair_succeeded=True,
        ),
        _make_record(task_id="t4", model="model-x", status="generation_error"),
        _make_record(task_id="t5", model="model-x", status="generation_error"),
    ]

    summary = aggregate_records(
        records,
        run_id="status-test",
        mode="mock",
        task_ids=["t1", "t2", "t3", "t4", "t5"],
        samples=1,
    )
    ms = summary.models["model-x"]
    assert ms.total_runs == 5
    assert ms.completed_runs == 3
    assert ms.failed_runs == 1
    assert ms.generation_errors == 2
    assert ms.incomplete_comparison is True
    assert summary.incomplete_comparison is True

    # Failure rate & Wilson 95% CI computed strictly over completed (1/3), NOT total (1/5) or (3/5)
    assert ms.failure_rate.count == 1
    assert ms.failure_rate.total == 3
    assert ms.failure_rate.rate == round(1 / 3, 4)
    assert ms.failure_rate.ci_95 == wilson_interval(1, 3)

    # Generation errors must NOT pollute Oracle A
    assert ms.oracle_breakdown["A"].count == 0
    assert ms.oracle_breakdown["B"].count == 1
    assert ms.oracle_breakdown["B"].total == 3
    assert ms.repair_success_rate.count == 1
    assert ms.repair_success_rate.total == 1

    md = render_summary_markdown(summary)
    assert "INCOMPLETE COMPARISON" in md
    assert "| `model-x` | 3/5 |" in md
    assert "2 (40.0%) INCOMPLETE" in md


def test_ten_percent_or_fewer_generation_errors_not_marked_incomplete() -> None:
    records = [
        _make_record(task_id=f"t{i}", model="model-clean", status="pass") for i in range(9)
    ] + [_make_record(task_id="t9", model="model-clean", status="generation_error")]

    summary = aggregate_records(
        records,
        run_id="clean-test",
        mode="mock",
        task_ids=[f"t{i}" for i in range(10)],
        samples=1,
    )
    ms = summary.models["model-clean"]
    assert ms.completed_runs == 9
    assert ms.generation_errors == 1
    assert ms.failed_runs == 0
    assert ms.incomplete_comparison is False
    assert summary.incomplete_comparison is False
    md = render_summary_markdown(summary)
    assert "INCOMPLETE COMPARISON" not in md


def test_legacy_raw_record_without_status_field_inferred_cleanly() -> None:
    legacy_gen_err = EvaluationRecord(
        task_id="t1",
        model="legacy-m",
        provider="openai",
        cache_key="k1",
        mode="live",
        code="",
        passed=False,
        failed_oracles=["A"],
        generation_error="Provider HTTP error: HTTPStatusError",
        report=OracleReport(task_id="t1", passed=False),
    )
    assert legacy_gen_err.resolved_status() == "generation_error"

    summary = aggregate_records(
        [legacy_gen_err],
        run_id="legacy-test",
        mode="replay",
        task_ids=["t1"],
        samples=1,
    )
    ms = summary.models["legacy-m"]
    assert ms.completed_runs == 0
    assert ms.failed_runs == 0
    assert ms.generation_errors == 1
    assert ms.oracle_breakdown["A"].count == 0


def test_common_tasks_comparison_12_vs_20_models() -> None:
    all_tasks = [f"task_{i:02d}" for i in range(1, 21)]
    # Model A completed tasks 1..12 (0 failures) and had generation_error on tasks 13..20
    records_a = [
        _make_record(task_id=tid, model="model-a", status="pass") for tid in all_tasks[:12]
    ] + [
        _make_record(task_id=tid, model="model-a", status="generation_error")
        for tid in all_tasks[12:]
    ]
    # Model B completed all 20 tasks: failed on task_03 (common 12) and task_18 (outside 12)
    records_b = []
    for tid in all_tasks:
        if tid in {"task_03", "task_18"}:
            records_b.append(
                _make_record(
                    task_id=tid,
                    model="model-b",
                    status="fail",
                    failed_oracles=["B"],
                    earliest_date="2028-03-12T08:00:00+00:00",
                )
            )
        else:
            records_b.append(_make_record(task_id=tid, model="model-b", status="pass"))

    summary = aggregate_records(
        records_a + records_b,
        run_id="common-12-vs-20",
        mode="mock",
        task_ids=all_tasks,
        samples=1,
    )
    cc = summary.common_tasks_comparison
    assert cc is not None
    assert cc.tasks_differ is True
    assert cc.common_tasks == all_tasks[:12]
    assert cc.per_model_completed_tasks == {"model-a": 12, "model-b": 20}

    # On the 12 common tasks: model-a is 0/12, model-b is 1/12 (task_18 excluded!)
    rate_a = cc.per_model_failure_rate["model-a"]
    rate_b = cc.per_model_failure_rate["model-b"]
    assert (rate_a.count, rate_a.total) == (0, 12)
    assert rate_a.ci_95 == wilson_interval(0, 12)
    assert (rate_b.count, rate_b.total) == (1, 12)
    assert rate_b.ci_95 == wilson_interval(1, 12)

    md = render_summary_markdown(summary)
    assert "## Common-Tasks Comparison" in md
    assert "Cross-model comparisons are only valid on the common subset of **12** task(s)" in md
    assert "Common tasks (12):" in md
    assert "task_01" in md and "task_12" in md
    assert "| `model-a` | 12/12 | 0/12 0.0%" in md
    assert "| `model-b` | 12/12 | 1/12 8.3%" in md
