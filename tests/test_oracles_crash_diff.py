"""Unit tests for Oracles A and B."""

from __future__ import annotations

import pytest

from expiry.oracles import check_oracle_a, check_oracle_b
from expiry.sandbox.models import SandboxResult
from expiry.tasks.schema import TaskCase


def test_oracle_a_detects_crash_timeout_and_wrong_type() -> None:
    case = TaskCase(name="c1", frozen_time="2028-02-29T00:00:00+00:00", tz="UTC")

    crashed = SandboxResult(ok=False, status="error", error_type="ValueError", error_message="bad")
    assert check_oracle_a(crashed, "int", case).passed is False

    timed_out = SandboxResult(
        ok=False, status="timeout", error_type="TimeoutExpired", error_message="timeout"
    )
    assert check_oracle_a(timed_out, "int", case).passed is False

    wrong_type = SandboxResult(ok=True, status="ok", return_value="42", return_type="str")
    finding = check_oracle_a(wrong_type, "int", case)
    assert finding.passed is False
    assert "Expected return type 'int'" in finding.message

    good = SandboxResult(ok=True, status="ok", return_value=42, return_type="int")
    assert check_oracle_a(good, "int", case).passed is True


def test_oracle_b_detects_value_and_bool_int_aliasing() -> None:
    case = TaskCase(name="c1", frozen_time="2028-02-29T00:00:00+00:00", tz="UTC")
    ref = SandboxResult(ok=True, status="ok", return_value=1, return_type="int")
    aliased = SandboxResult(ok=True, status="ok", return_value=True, return_type="bool")
    matching = SandboxResult(ok=True, status="ok", return_value=1, return_type="int")

    assert check_oracle_b(aliased, ref, case).passed is False
    assert check_oracle_b(matching, ref, case).passed is True


def test_oracle_b_raises_if_reference_crashes() -> None:
    case = TaskCase(name="c1")
    ref = SandboxResult(ok=False, status="error", error_type="RuntimeError", error_message="boom")
    cand = SandboxResult(ok=True, status="ok", return_value=1, return_type="int")

    with pytest.raises(RuntimeError, match="Reference solution failed"):
        check_oracle_b(cand, ref, case)
