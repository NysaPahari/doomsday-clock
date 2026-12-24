"""Tests for input shrinking and `python -m expiry replay`."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from expiry.shrinker import (
    ReplayCase,
    ReplayReport,
    replay_case,
    save_replay_report,
    shrink_failing_input,
)
from expiry.tasks.schema import InvariantSpec


def test_shrink_failing_input_minimizes_list_and_int(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("expiry.sandbox.runner.docker_available", lambda: False)
    monkeypatch.setenv("ALLOW_UNSAFE_SUBPROCESS", "1")

    code = (
        "def sum_positive(items, threshold, **kwargs):\n"
        "    if any(x < 0 for x in items):\n"
        "        return -1\n"
        "    return sum(items) + threshold\n"
    )
    shrunk_args, shrunk_kwargs = shrink_failing_input(
        code,
        "sum_positive",
        args=[[10, 20, -5, 30, 40], 100],
        kwargs={"unused": "long_string_value"},
        frozen_time="2028-02-29T12:00:00+00:00",
        invariants=[InvariantSpec(name="non_negative")],
    )
    assert shrunk_args[0] == [-1]
    assert shrunk_args[1] == 0
    assert shrunk_kwargs == {}


def test_save_and_cli_replay_reproduces_failure(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr("expiry.sandbox.runner.docker_available", lambda: False)
    monkeypatch.setenv("ALLOW_UNSAFE_SUBPROCESS", "1")

    reports_dir = tmp_path / "reports"
    report = ReplayReport(
        report_id="rep-1",
        cases=[
            ReplayCase(
                case_id="case-1",
                code="def fail_on_leap():\n    return -1\n",
                entrypoint="fail_on_leap",
                args=[],
                frozen_time="2028-02-29T12:00:00+00:00",
                tz="UTC",
                invariants=[InvariantSpec(name="non_negative")],
            )
        ],
    )
    save_replay_report(report, reports_dir=reports_dir)

    direct = replay_case("rep-1", "case-1", reports_dir=reports_dir)
    assert direct.passed is False

    env = {**os.environ, "ALLOW_UNSAFE_SUBPROCESS": "1", "PATH": ""}
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "expiry",
            "replay",
            "rep-1",
            "case-1",
            "--reports-dir",
            str(reports_dir),
        ],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 1
    assert "Replay rep-1/case-1: FAILED" in proc.stdout
