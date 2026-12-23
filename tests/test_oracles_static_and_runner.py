"""Unit tests for Oracle E static warnings and the combined oracle runner."""

from __future__ import annotations

import pytest

from expiry.oracles import check_oracle_e, run_oracles
from expiry.sandbox import DockerSandboxRunner
from expiry.tasks.schema import InvariantSpec, TaskCase, TaskSpec


def test_oracle_e_flags_stale_assumptions_as_warnings() -> None:
    code = (
        "import datetime as dt\n"
        "def f():\n"
        "    y = 2026\n"
        "    cutoff = '2025-12-31'\n"
        "    u = dt.datetime.utcnow()\n"
        "    n = dt.datetime.now()\n"
        "    a = dt.datetime.now(dt.timezone.utc)\n"
        "    d = dt.timedelta(days=365)\n"
        "    return (y, cutoff, u, n, a, d)\n"
    )
    warnings = check_oracle_e(code)
    kinds = {w.details["kind"] for w in warnings}

    assert "hardcoded_year" in kinds
    assert "hardcoded_date_literal" in kinds
    assert "utcnow" in kinds
    assert "approx_timedelta" in kinds
    assert "naive_aware_mixing" in kinds
    assert all(w.is_warning is True and w.passed is True for w in warnings)


def test_run_oracles_combines_results_and_warnings_do_not_fail(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("expiry.sandbox.runner.docker_available", lambda: False)
    monkeypatch.setenv("ALLOW_UNSAFE_SUBPROCESS", "1")

    task = TaskSpec(
        id="sample",
        title="Sample",
        prompt="Return non-negative int",
        entrypoint="calc",
        reference_solution="def calc(x):\n    return x + 1\n",
        naive_solution="def calc(x):\n    y = 2026\n    return -1\n",
        tz_invariant=True,
        cases=[
            TaskCase(
                name="c1",
                args=[1],
                frozen_time="2028-02-29T12:00:00+00:00",
                tz="UTC",
                expected_type="int",
            )
        ],
        invariants=[InvariantSpec(name="non_negative")],
    )

    runner = DockerSandboxRunner()
    ref_report = run_oracles(task, task.reference_solution, runner=runner)
    assert ref_report.passed is True
    assert ref_report.earliest_failure is None

    # Warnings alone must not mark a passing solution as failed.
    warn_only_code = "def calc(x):\n    _unused = 2026\n    return x + 1\n"
    warn_report = run_oracles(task, warn_only_code, runner=runner)
    assert warn_report.passed is True
    assert len(warn_report.warnings) == 1

    naive_report = run_oracles(task, task.naive_solution, runner=runner)
    assert naive_report.passed is False
    assert naive_report.earliest_failure is not None
    assert len(naive_report.warnings) >= 1
