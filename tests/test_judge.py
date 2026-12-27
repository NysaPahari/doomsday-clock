"""Tests for `python -m expiry judge` offline verification."""

from __future__ import annotations

from expiry.judge import _step_demo_server_check


def test_judge_demo_server_check_passes() -> None:
    ok, detail = _step_demo_server_check()
    assert ok is True, detail
    assert "recorded" in detail


def test_judge_quick_flag_and_representative_tasks() -> None:
    from expiry.cli import build_parser
    from expiry.judge import QUICK_REPRESENTATIVE_TASKS
    from expiry.tasks import load_tasks_dir

    all_ids = {t.id for t in load_tasks_dir()}
    assert len(QUICK_REPRESENTATIVE_TASKS) == 5
    assert set(QUICK_REPRESENTATIVE_TASKS).issubset(all_ids)

    parsed = build_parser().parse_args(["judge", "--quick"])
    assert parsed.quick is True
