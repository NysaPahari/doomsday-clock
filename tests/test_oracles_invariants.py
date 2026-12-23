"""Unit tests for Oracle C named invariants."""

from __future__ import annotations

import pytest

from expiry.oracles import check_oracle_c
from expiry.sandbox.models import SandboxResult
from expiry.tasks.schema import InvariantSpec, TaskCase


def test_invariants_numeric_and_range() -> None:
    case = TaskCase(name="num")
    res_ok = SandboxResult(ok=True, status="ok", return_value=5, return_type="int")
    res_neg = SandboxResult(ok=True, status="ok", return_value=-1, return_type="int")
    res_bool = SandboxResult(ok=True, status="ok", return_value=True, return_type="bool")

    specs = [
        InvariantSpec(name="non_negative"),
        InvariantSpec(name="positive"),
        InvariantSpec(name="in_range", params={"min": 0, "max": 10}),
    ]
    assert all(f.passed for f in check_oracle_c(res_ok, specs, case))
    assert all(not f.passed for f in check_oracle_c(res_neg, specs, case))
    assert all(not f.passed for f in check_oracle_c(res_bool, specs, case))


def test_invariants_dates_and_dom_clamping() -> None:
    case = TaskCase(
        name="jan31",
        args=["2028-01-31", 1],
        frozen_time="2028-01-31T12:00:00+00:00",
        tz="UTC",
    )
    good = SandboxResult(ok=True, status="ok", return_value="2028-02-29", return_type="str")
    overflow = SandboxResult(ok=True, status="ok", return_value="2028-03-02", return_type="str")

    specs = [
        InvariantSpec(name="valid_iso_date"),
        InvariantSpec(name="after_frozen_date"),
        InvariantSpec(name="same_or_earlier_dom"),
        InvariantSpec(name="exact_month_offset"),
    ]
    assert all(f.passed for f in check_oracle_c(good, specs, case))
    findings = check_oracle_c(overflow, specs, case)
    assert findings[0].passed is True
    assert findings[1].passed is True
    assert findings[2].passed is True
    assert findings[3].passed is False


def test_invariant_tz_aware_iso_datetime() -> None:
    case = TaskCase(name="dt")
    aware = SandboxResult(
        ok=True, status="ok", return_value="2028-03-01T00:00:00+05:30", return_type="str"
    )
    naive = SandboxResult(
        ok=True, status="ok", return_value="2028-03-01T00:00:00", return_type="str"
    )
    spec = [InvariantSpec(name="tz_aware_iso_datetime")]

    assert check_oracle_c(aware, spec, case)[0].passed is True
    assert check_oracle_c(naive, spec, case)[0].passed is False


def test_unknown_invariant_raises() -> None:
    case = TaskCase(name="x")
    res = SandboxResult(ok=True, status="ok", return_value=1, return_type="int")
    with pytest.raises(ValueError, match="Unknown invariant"):
        check_oracle_c(res, [InvariantSpec(name="does_not_exist")], case)
