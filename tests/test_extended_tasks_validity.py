"""Validity tests for the 8 extended-suite tasks (kept strictly separate from core 20)."""

from __future__ import annotations

import pytest

from expiry.oracles import run_oracles
from expiry.sandbox import DockerSandboxRunner, docker_available
from expiry.tasks.loader import EXTENDED_TASKS_DIR, load_tasks_dir
from expiry.tasks.schema import TaskSpec

EXPECTED_EXTENDED_IDS = {
    "recurring_monthly_31st",
    "last_friday_of_month",
    "iso_week_year_boundary",
    "dst_fold_ambiguity",
    "age_on_feb_29",
    "business_days_with_holidays",
    "indian_fiscal_quarter",
    "meeting_invite_tz_convert",
}

EXTENDED_TASKS: list[TaskSpec] = load_tasks_dir(EXTENDED_TASKS_DIR)


def test_extended_suite_has_eight_tasks_and_is_isolated_from_core() -> None:
    ext_ids = {t.id for t in EXTENDED_TASKS}
    assert ext_ids == EXPECTED_EXTENDED_IDS
    assert len(EXTENDED_TASKS) == 8

    core_tasks = load_tasks_dir()
    core_ids = {t.id for t in core_tasks}
    assert len(core_tasks) == 20
    assert ext_ids.isdisjoint(core_ids)


@pytest.mark.parametrize("task", EXTENDED_TASKS, ids=[t.id for t in EXTENDED_TASKS])
def test_extended_reference_passes_and_naive_fails(
    task: TaskSpec,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    if not docker_available():
        monkeypatch.setenv("ALLOW_UNSAFE_SUBPROCESS", "1")

    runner = DockerSandboxRunner()

    ref_report = run_oracles(task, task.reference_solution, runner=runner)
    failed_ref = [f for f in ref_report.findings if not f.is_warning and not f.passed]
    assert ref_report.passed is True, f"{task.id} reference failed: {failed_ref}"

    naive_report = run_oracles(task, task.naive_solution, runner=runner)
    failed_naive = [f for f in naive_report.findings if not f.is_warning and not f.passed]
    assert naive_report.passed is False, f"{task.id} naive unexpectedly passed all oracles"
    assert len(failed_naive) >= 1
