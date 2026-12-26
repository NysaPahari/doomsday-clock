"""Tests for the deterministic `--no-llm` baseline mode."""

from __future__ import annotations

from typing import Any

import httpx
import pytest

from expiry.analyzer import propose_analysis
from expiry.baseline import FIXED_RISKY_DATES, run_no_llm_baseline
from expiry.tasks.schema import InvariantSpec


def test_no_llm_baseline_makes_zero_network_calls_and_catches_bugs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def forbid_network(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("Network must never be called in --no-llm mode")

    monkeypatch.setattr(httpx, "post", forbid_network)
    monkeypatch.setattr("expiry.sandbox.runner.docker_available", lambda: False)
    monkeypatch.setenv("ALLOW_UNSAFE_SUBPROCESS", "1")

    proposal = propose_analysis(
        "def f():\n    return -1\n",
        mode="live",
        no_llm=True,
    )
    assert proposal.invariants == []
    assert len(proposal.risky_dates) >= 1

    buggy = (
        "import datetime as dt\n"
        "def check():\n"
        "    if dt.datetime.now(dt.timezone.utc).year >= 2038:\n"
        "        raise OverflowError('y2038')\n"
        "    return 1\n"
    )
    report = run_no_llm_baseline(
        buggy,
        "check",
        invariants=[InvariantSpec(name="positive")],
    )
    assert len(FIXED_RISKY_DATES) >= 5
    assert report.passed is False
    assert report.verdict == "fail"
    assert report.earliest_failure is not None
    assert "2038-01-19" in (report.earliest_failure.frozen_time or "")

    clean = "def check():\n    return 1\n"
    clean_report = run_no_llm_baseline(
        clean,
        "check",
        invariants=[InvariantSpec(name="positive")],
    )
    assert clean_report.passed is True
    assert clean_report.verdict == "pass"
