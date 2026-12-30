"""Named invariant library and Oracle C evaluator."""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from typing import Any
from zoneinfo import ZoneInfo

from expiry.oracles.models import OracleFinding
from expiry.sandbox.models import SandboxResult
from expiry.tasks.schema import InvariantSpec, TaskCase

InvariantFn = Callable[[Any, TaskCase, dict[str, Any]], tuple[bool, str]]


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _parse_iso_date_or_datetime(value: Any) -> dt.date | None:
    if not isinstance(value, str):
        return None
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = f"{normalized[:-1]}+00:00"
    try:
        return dt.date.fromisoformat(normalized)
    except ValueError:
        pass
    try:
        return dt.datetime.fromisoformat(normalized).date()
    except ValueError:
        return None


def _frozen_date_in_case_tz(case: TaskCase, tz_override: str | None = None) -> dt.date | None:
    if not case.frozen_time:
        return None
    normalized = case.frozen_time.strip()
    if normalized.endswith("Z"):
        normalized = f"{normalized[:-1]}+00:00"
    parsed = dt.datetime.fromisoformat(normalized)
    tz_info = ZoneInfo(tz_override or case.tz)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=tz_info).date()
    return parsed.astimezone(tz_info).date()


def _inv_non_negative(value: Any, _case: TaskCase, _params: dict[str, Any]) -> tuple[bool, str]:
    ok = _is_number(value) and value >= 0
    return ok, "Value is non-negative" if ok else f"Expected non-negative number, got {value!r}"


def _inv_positive(value: Any, _case: TaskCase, _params: dict[str, Any]) -> tuple[bool, str]:
    ok = _is_number(value) and value > 0
    return ok, "Value is positive" if ok else f"Expected positive number, got {value!r}"


def _inv_in_range(value: Any, _case: TaskCase, params: dict[str, Any]) -> tuple[bool, str]:
    if "min" not in params or "max" not in params:
        return True, "No min/max bounds configured; skipped"
    low = params["min"]
    high = params["max"]
    ok = _is_number(value) and low <= value <= high
    return ok, (
        f"Value {value!r} in [{low}, {high}]"
        if ok
        else f"Expected value in [{low}, {high}], got {value!r}"
    )


def _inv_valid_iso_date(value: Any, _case: TaskCase, _params: dict[str, Any]) -> tuple[bool, str]:
    if not isinstance(value, str):
        return False, f"Expected ISO date string, got {type(value).__name__}"
    try:
        dt.date.fromisoformat(value)
    except ValueError as exc:
        return False, f"Invalid ISO date {value!r}: {exc}"
    return True, "Valid ISO date"


def _inv_valid_iso_datetime(
    value: Any, _case: TaskCase, _params: dict[str, Any]
) -> tuple[bool, str]:
    if not isinstance(value, str):
        return False, f"Expected ISO datetime string, got {type(value).__name__}"
    normalized = f"{value[:-1]}+00:00" if value.endswith("Z") else value
    try:
        dt.datetime.fromisoformat(normalized)
    except ValueError as exc:
        return False, f"Invalid ISO datetime {value!r}: {exc}"
    return True, "Valid ISO datetime"


def _inv_tz_aware_iso_datetime(
    value: Any, _case: TaskCase, _params: dict[str, Any]
) -> tuple[bool, str]:
    if not isinstance(value, str):
        return False, f"Expected ISO datetime string, got {type(value).__name__}"
    normalized = f"{value[:-1]}+00:00" if value.endswith("Z") else value
    try:
        parsed = dt.datetime.fromisoformat(normalized)
    except ValueError as exc:
        return False, f"Invalid ISO datetime {value!r}: {exc}"
    if parsed.tzinfo is None:
        return False, f"Expected timezone-aware ISO datetime, got naive {value!r}"
    return True, "Timezone-aware ISO datetime"


def _inv_not_before_frozen_date(
    value: Any, case: TaskCase, _params: dict[str, Any]
) -> tuple[bool, str]:
    frozen_date = _frozen_date_in_case_tz(case)
    if frozen_date is None:
        return True, "No frozen_time configured; skipped"
    result_date = _parse_iso_date_or_datetime(value)
    if result_date is None:
        return False, f"Expected ISO date/datetime, got {value!r}"
    ok = result_date >= frozen_date
    return ok, (
        f"Date {result_date.isoformat()} >= frozen date {frozen_date.isoformat()}"
        if ok
        else f"Date {result_date.isoformat()} precedes frozen date {frozen_date.isoformat()}"
    )


def _inv_after_frozen_date(value: Any, case: TaskCase, params: dict[str, Any]) -> tuple[bool, str]:
    frozen_date = _frozen_date_in_case_tz(case, tz_override=params.get("tz"))
    if frozen_date is None:
        return True, "No frozen_time configured; skipped"
    result_date = _parse_iso_date_or_datetime(value)
    if result_date is None:
        return False, f"Expected ISO date/datetime, got {value!r}"
    ok = result_date > frozen_date
    return ok, (
        f"Date {result_date.isoformat()} > frozen date {frozen_date.isoformat()}"
        if ok
        else f"Date {result_date.isoformat()} is not after frozen date {frozen_date.isoformat()}"
    )


def _inv_same_or_earlier_dom(
    value: Any, case: TaskCase, _params: dict[str, Any]
) -> tuple[bool, str]:
    if not case.args or not isinstance(case.args[0], str):
        return True, "No ISO start date argument; skipped"
    start_date = _parse_iso_date_or_datetime(case.args[0])
    result_date = _parse_iso_date_or_datetime(value)
    if start_date is None or result_date is None:
        return False, f"Expected ISO dates for start/result, got {case.args[0]!r} -> {value!r}"
    ok = result_date.day <= start_date.day
    return ok, (
        f"Day-of-month {result_date.day} <= {start_date.day}"
        if ok
        else f"Day-of-month overflowed from {start_date.day} to {result_date.day} ({value})"
    )


def _inv_exact_month_offset(value: Any, case: TaskCase, params: dict[str, Any]) -> tuple[bool, str]:
    if not case.args or not isinstance(case.args[0], str):
        return True, "No ISO start date argument; skipped"
    start_date = _parse_iso_date_or_datetime(case.args[0])
    result_date = _parse_iso_date_or_datetime(value)
    if start_date is None or result_date is None:
        return False, f"Expected ISO dates for start/result, got {case.args[0]!r} -> {value!r}"
    months = params.get("months")
    if months is None:
        if (
            len(case.args) > 1
            and isinstance(case.args[1], int)
            and not isinstance(case.args[1], bool)
        ):
            months = case.args[1]
        else:
            months = 1
    actual_offset = (result_date.year * 12 + result_date.month) - (
        start_date.year * 12 + start_date.month
    )
    ok = actual_offset == months
    return ok, (
        f"Month offset {actual_offset} == {months}"
        if ok
        else f"Expected month offset {months}, got {actual_offset} ({value})"
    )


def _inv_has_keys(value: Any, _case: TaskCase, params: dict[str, Any]) -> tuple[bool, str]:
    if not isinstance(value, dict):
        return False, f"Expected dict, got {type(value).__name__}"
    required = list(params.get("keys", []))
    missing = [k for k in required if k not in value]
    if missing:
        return False, f"Missing required keys: {missing}"
    return True, f"All required keys present: {required}"


INVARIANT_REGISTRY: dict[str, InvariantFn] = {
    "non_negative": _inv_non_negative,
    "positive": _inv_positive,
    "in_range": _inv_in_range,
    "valid_iso_date": _inv_valid_iso_date,
    "valid_iso_datetime": _inv_valid_iso_datetime,
    "tz_aware_iso_datetime": _inv_tz_aware_iso_datetime,
    "not_before_frozen_date": _inv_not_before_frozen_date,
    "after_frozen_date": _inv_after_frozen_date,
    "same_or_earlier_dom": _inv_same_or_earlier_dom,
    "exact_month_offset": _inv_exact_month_offset,
    "has_keys": _inv_has_keys,
}


def check_oracle_c(
    result: SandboxResult,
    invariants: list[InvariantSpec],
    case: TaskCase,
) -> list[OracleFinding]:
    """Oracle C: evaluate named invariants against the execution result."""
    findings: list[OracleFinding] = []
    for spec in invariants:
        fn = INVARIANT_REGISTRY.get(spec.name)
        if fn is None:
            raise ValueError(f"Unknown invariant: {spec.name!r}")

        if not result.ok:
            findings.append(
                OracleFinding(
                    oracle="C",
                    passed=False,
                    case_name=case.name,
                    frozen_time=case.frozen_time,
                    tz=case.tz,
                    message=f"Invariant {spec.name!r} failed: execution did not succeed",
                    details={"invariant": spec.name, "params": spec.params},
                )
            )
            continue

        passed, message = fn(result.return_value, case, spec.params)
        findings.append(
            OracleFinding(
                oracle="C",
                passed=passed,
                case_name=case.name,
                frozen_time=case.frozen_time,
                tz=case.tz,
                message=f"[{spec.name}] {message}",
                details={"invariant": spec.name, "params": spec.params},
            )
        )
    return findings
