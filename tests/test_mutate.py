"""Tests for AST date/timezone mutation testing and survivor reporting."""

from __future__ import annotations

from pathlib import Path

import pytest

from expiry.mutate import generate_mutants, run_mutation_testing
from expiry.tasks import get_task


def test_generate_mutants_produces_realistic_date_operators() -> None:
    task = get_task("subscription_renewal")
    mutants = generate_mutants(task)
    ops = {m.operator for m in mutants}
    assert len(mutants) >= 4
    assert "month_to_30_days" in ops
    assert "drop_month_end_clamp" in ops
    assert "naive_datetime" in ops or "utcnow_or_local_date" in ops
    assert "hardcode_year" in ops


def test_run_mutation_testing_writes_summary_and_survivors(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr("expiry.sandbox.runner.docker_available", lambda: False)
    monkeypatch.setenv("ALLOW_UNSAFE_SUBPROCESS", "1")

    out_dir, summary = run_mutation_testing(
        tasks_dir="tasks",
        out_dir=tmp_path / "mutation",
        max_per_task=2,
        jobs=1,
        task_ids=["add_months"],
    )
    assert (out_dir / "summary.json").is_file()
    assert (out_dir / "summary.md").is_file()
    assert (out_dir / "survivors.md").is_file()
    assert summary.total_generated == 2
    assert summary.total_killed + summary.total_survived == 2

    surv_md = (out_dir / "survivors.md").read_text(encoding="utf-8")
    assert "My Classification" in surv_md


def test_drop_all_tz_conversions_recreates_dst_bug() -> None:
    task = get_task("duration_between_local_times")
    mutants = generate_mutants(task)
    drop_all = [m for m in mutants if m.operator == "drop_all_tz_conversions"]
    assert len(drop_all) == 1
    assert ".astimezone(" not in drop_all[0].code


def test_mutant_ids_are_deterministic_and_order_independent() -> None:
    task = get_task("duration_between_local_times")
    first = generate_mutants(task)
    second = generate_mutants(task)
    assert [m.mutant_id for m in first] == [m.mutant_id for m in second]
    assert len({m.mutant_id for m in first}) == len(first)
    for m in first:
        assert m.mutant_id.startswith(f"{task.id}__{m.operator}__")
        assert "_m0" not in m.mutant_id
