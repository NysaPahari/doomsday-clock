"""Validity tests ensuring every task's reference passes all oracles and naive fails >= 1."""

from __future__ import annotations

import pytest

from expiry.oracles import run_oracles
from expiry.sandbox import DockerSandboxRunner
from expiry.tasks import TaskSpec, load_tasks_dir

EXPECTED_TASK_IDS = {
    "add_months",
    "subscription_renewal",
    "calculate_age",
    "trial_expiry",
    "midnight_rollover_ist",
    "days_until_deadline",
    "is_business_day",
    "next_weekday",
    "elapsed_working_days",
    "billing_cycle_end",
    "last_day_of_month",
    "iso_week_number",
    "quarter_of_year",
    "indian_fiscal_year",
    "age_in_months",
    "session_expiry",
    "unix_timestamp_2038",
    "medicine_reminder_times",
    "duration_between_local_times",
    "countdown_to_event",
}

ALL_TASKS: list[TaskSpec] = load_tasks_dir()


def test_all_twenty_tasks_present() -> None:
    loaded_ids = {t.id for t in ALL_TASKS}
    assert loaded_ids == EXPECTED_TASK_IDS
    assert len(ALL_TASKS) == 20


@pytest.mark.parametrize("task", ALL_TASKS, ids=[t.id for t in ALL_TASKS])
def test_reference_passes_all_oracles_and_naive_fails_at_least_one(
    task: TaskSpec,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("expiry.sandbox.runner.docker_available", lambda: False)
    monkeypatch.setenv("ALLOW_UNSAFE_SUBPROCESS", "1")

    runner = DockerSandboxRunner()

    ref_report = run_oracles(task, task.reference_solution, runner=runner)
    failed_ref = [f for f in ref_report.findings if not f.is_warning and not f.passed]
    assert ref_report.passed is True, f"{task.id} reference failed: {failed_ref}"
    assert failed_ref == []

    naive_report = run_oracles(task, task.naive_solution, runner=runner)
    failed_naive = [f for f in naive_report.findings if not f.is_warning and not f.passed]
    assert naive_report.passed is False, f"{task.id} naive unexpectedly passed all oracles"
    assert len(failed_naive) >= 1
    assert naive_report.earliest_failure is not None
