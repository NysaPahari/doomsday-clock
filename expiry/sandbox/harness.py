"""Standalone execution harness run inside the Docker sandbox.

This module intentionally avoids importing anything from `expiry` so it can be
copied directly into `Dockerfile.sandbox` as `/app/harness.py`.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import decimal
import io
import json
import os
import sys
import time
import traceback
from typing import Any
from zoneinfo import ZoneInfo

import time_machine

MAX_OUTPUT_CHARS = 65_536


def _truncate_output(text: str, limit: int = MAX_OUTPUT_CHARS) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + "\n... [output truncated]"


def _json_safe(value: Any) -> Any:
    """Convert common Python return values into JSON-serializable structures."""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, (dt.datetime, dt.date, dt.time)):
        return value.isoformat()
    if isinstance(value, decimal.Decimal):
        return str(value)
    if isinstance(value, (bytes, bytearray)):
        return value.decode("utf-8", errors="replace")
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, (set, frozenset)):
        return [_json_safe(item) for item in sorted(value, key=repr)]
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    return repr(value)


def _resolve_frozen_datetime(frozen_time: str, tz_name: str) -> dt.datetime:
    """Parse an ISO timestamp and anchor naive values in the target time zone."""
    normalized = frozen_time.strip()
    if normalized.endswith("Z"):
        normalized = f"{normalized[:-1]}+00:00"
    parsed = dt.datetime.fromisoformat(normalized)
    tz_info = ZoneInfo(tz_name)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=tz_info)
    return parsed.astimezone(tz_info)


def _apply_timezone(tz_name: str) -> None:
    """Configure process-local time zone for naive datetime/time calls."""
    # Validate the zone name early so bad tz values surface as errors.
    ZoneInfo(tz_name)
    os.environ["TZ"] = tz_name
    if hasattr(time, "tzset"):
        time.tzset()


def _check_scan_invariant(name: str, params: dict[str, Any], value: Any) -> tuple[bool, str]:
    """Evaluate lightweight in-harness invariants for daily scan mode."""
    if name == "non_negative":
        ok = isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0
        return ok, f"Expected non-negative number, got {value!r}"
    if name == "positive":
        ok = isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0
        return ok, f"Expected positive number, got {value!r}"
    if name == "in_range":
        if "min" not in params or "max" not in params:
            return True, "No min/max bounds configured; skipped"
        low, high = params["min"], params["max"]
        ok = (
            isinstance(value, (int, float)) and not isinstance(value, bool) and low <= value <= high
        )
        return ok, f"Expected value in [{low}, {high}], got {value!r}"
    if name == "valid_iso_date":
        if not isinstance(value, str):
            return False, f"Expected ISO date string, got {type(value).__name__}"
        try:
            dt.date.fromisoformat(value)
        except ValueError as exc:
            return False, f"Invalid ISO date {value!r}: {exc}"
        return True, "ok"
    if name == "valid_iso_datetime":
        if not isinstance(value, str):
            return False, f"Expected ISO datetime string, got {type(value).__name__}"
        norm = f"{value[:-1]}+00:00" if value.endswith("Z") else value
        try:
            dt.datetime.fromisoformat(norm)
        except ValueError as exc:
            return False, f"Invalid ISO datetime {value!r}: {exc}"
        return True, "ok"
    if name == "tz_aware_iso_datetime":
        if not isinstance(value, str):
            return False, f"Expected ISO datetime string, got {type(value).__name__}"
        norm = f"{value[:-1]}+00:00" if value.endswith("Z") else value
        try:
            parsed = dt.datetime.fromisoformat(norm)
        except ValueError as exc:
            return False, f"Invalid ISO datetime {value!r}: {exc}"
        if parsed.tzinfo is None:
            return False, f"Expected timezone-aware ISO datetime, got naive {value!r}"
        return True, "ok"
    if name == "has_keys":
        if not isinstance(value, dict):
            return False, f"Expected dict, got {type(value).__name__}"
        missing = [k for k in params.get("keys", []) if k not in value]
        return not missing, f"Missing keys: {missing}"
    return True, "ok"


def _execute_scan(payload: dict[str, Any]) -> dict[str, Any]:
    """Scan daily dates inside a single process to locate the earliest failing date."""
    code = payload["code"]
    func_name = payload["func_name"]
    args = payload.get("args") or []
    kwargs = payload.get("kwargs") or {}
    tz_name = payload.get("tz") or "UTC"
    start_day = dt.date.fromisoformat(payload.get("scan_start") or "2027-01-01")
    end_day = dt.date.fromisoformat(payload.get("scan_end") or "2040-12-31")
    expected_type = payload.get("expected_type")
    reference_code = payload.get("reference_code")
    invariants = payload.get("invariants") or []

    stdout_buf = io.StringIO()
    stderr_buf = io.StringIO()

    try:
        _apply_timezone(tz_name)
        tz_info = ZoneInfo(tz_name)
        cand_ns: dict[str, Any] = {"__name__": "__sandbox__"}
        ref_ns: dict[str, Any] = {"__name__": "__sandbox_ref__"}

        with contextlib.redirect_stdout(stdout_buf), contextlib.redirect_stderr(stderr_buf):
            exec(compile(code, "<candidate>", "exec"), cand_ns)
            target = cand_ns.get(func_name)
            if target is None or not callable(target):
                raise AttributeError(f"Function {func_name!r} not found or not callable")

            ref_target = None
            if reference_code:
                exec(compile(reference_code, "<reference>", "exec"), ref_ns)
                ref_target = ref_ns.get(func_name)

            dates_checked = 0
            cur = start_day
            one_day = dt.timedelta(days=1)

            while cur <= end_day:
                dates_checked += 1
                target_dt = dt.datetime(cur.year, cur.month, cur.day, 12, 0, 0, tzinfo=tz_info)
                with time_machine.travel(target_dt, tick=False):
                    try:
                        value = target(*args, **kwargs)
                    except (Exception, SystemExit) as exc:
                        return {
                            "ok": True,
                            "status": "ok",
                            "return_value": {
                                "passed": False,
                                "earliest_failing_date": target_dt.isoformat(),
                                "failed_oracle": "A",
                                "reason": f"{type(exc).__name__}: {exc}",
                                "dates_checked": dates_checked,
                            },
                            "return_type": "dict",
                            "error_type": None,
                            "error_message": None,
                            "traceback": None,
                            "stdout": stdout_buf.getvalue(),
                            "stderr": stderr_buf.getvalue(),
                        }

                    actual_type = type(value).__name__
                    if expected_type is not None and actual_type != expected_type:
                        return {
                            "ok": True,
                            "status": "ok",
                            "return_value": {
                                "passed": False,
                                "earliest_failing_date": target_dt.isoformat(),
                                "failed_oracle": "A",
                                "reason": f"Expected type {expected_type!r}, got {actual_type!r}",
                                "dates_checked": dates_checked,
                            },
                            "return_type": "dict",
                            "error_type": None,
                            "error_message": None,
                            "traceback": None,
                            "stdout": stdout_buf.getvalue(),
                            "stderr": stderr_buf.getvalue(),
                        }

                    json_val = _json_safe(value)
                    if ref_target is not None:
                        ref_val = ref_target(*args, **kwargs)
                        if type(ref_val).__name__ != actual_type or _json_safe(ref_val) != json_val:
                            return {
                                "ok": True,
                                "status": "ok",
                                "return_value": {
                                    "passed": False,
                                    "earliest_failing_date": target_dt.isoformat(),
                                    "failed_oracle": "B",
                                    "reason": (
                                        f"Mismatch vs reference: expected {_json_safe(ref_val)!r}, "
                                        f"got {json_val!r}"
                                    ),
                                    "dates_checked": dates_checked,
                                },
                                "return_type": "dict",
                                "error_type": None,
                                "error_message": None,
                                "traceback": None,
                                "stdout": stdout_buf.getvalue(),
                                "stderr": stderr_buf.getvalue(),
                            }

                    for inv in invariants:
                        inv_name = inv["name"] if isinstance(inv, dict) else str(inv)
                        inv_params = inv.get("params", {}) if isinstance(inv, dict) else {}
                        ok, msg = _check_scan_invariant(inv_name, inv_params, json_val)
                        if not ok:
                            return {
                                "ok": True,
                                "status": "ok",
                                "return_value": {
                                    "passed": False,
                                    "earliest_failing_date": target_dt.isoformat(),
                                    "failed_oracle": "C",
                                    "reason": f"[{inv_name}] {msg}",
                                    "dates_checked": dates_checked,
                                },
                                "return_type": "dict",
                                "error_type": None,
                                "error_message": None,
                                "traceback": None,
                                "stdout": stdout_buf.getvalue(),
                                "stderr": stderr_buf.getvalue(),
                            }

                cur += one_day

        return {
            "ok": True,
            "status": "ok",
            "return_value": {
                "passed": True,
                "earliest_failing_date": None,
                "failed_oracle": None,
                "reason": "All scanned dates passed",
                "dates_checked": dates_checked,
            },
            "return_type": "dict",
            "error_type": None,
            "error_message": None,
            "traceback": None,
            "stdout": stdout_buf.getvalue(),
            "stderr": stderr_buf.getvalue(),
        }
    except (Exception, SystemExit) as exc:
        return {
            "ok": False,
            "status": "error",
            "return_value": None,
            "return_type": None,
            "error_type": type(exc).__name__,
            "error_message": str(exc),
            "traceback": traceback.format_exc(),
            "stdout": stdout_buf.getvalue(),
            "stderr": stderr_buf.getvalue(),
        }


def execute_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Execute a target function inside an optional frozen-time context."""
    if payload.get("mode") == "scan":
        return _execute_scan(payload)

    code = payload["code"]
    func_name = payload["func_name"]
    args = payload.get("args") or []
    kwargs = payload.get("kwargs") or {}
    frozen_time = payload.get("frozen_time")
    tz_name = payload.get("tz") or "UTC"

    stdout_buf = io.StringIO()
    stderr_buf = io.StringIO()

    result: dict[str, Any] = {
        "ok": False,
        "status": "error",
        "return_value": None,
        "return_type": None,
        "error_type": None,
        "error_message": None,
        "traceback": None,
        "stdout": "",
        "stderr": "",
    }

    try:
        _apply_timezone(tz_name)
        travel_ctx: contextlib.AbstractContextManager[Any]
        if frozen_time is not None:
            target_dt = _resolve_frozen_datetime(frozen_time, tz_name)
            travel_ctx = time_machine.travel(target_dt, tick=False)
        else:
            travel_ctx = contextlib.nullcontext()

        namespace: dict[str, Any] = {"__name__": "__sandbox__"}
        with (
            contextlib.redirect_stdout(stdout_buf),
            contextlib.redirect_stderr(stderr_buf),
            travel_ctx,
        ):
            exec(compile(code, "<candidate>", "exec"), namespace)
            target = namespace.get(func_name)
            if target is None or not callable(target):
                raise AttributeError(f"Function {func_name!r} not found or not callable")
            value = target(*args, **kwargs)
            if payload.get("check_determinism"):
                second_value = target(*args, **kwargs)
                if type(second_value) is not type(value) or _json_safe(second_value) != _json_safe(
                    value
                ):
                    result.update(
                        {
                            "ok": False,
                            "status": "inconclusive",
                            "error_type": "NonDeterministicError",
                            "error_message": (
                                "Non-deterministic output across identical runs at the same "
                                f"frozen time: {_json_safe(value)!r} vs "
                                f"{_json_safe(second_value)!r}"
                            ),
                        }
                    )
                    return result

        result.update(
            {
                "ok": True,
                "status": "ok",
                "return_value": _json_safe(value),
                "return_type": type(value).__name__,
            }
        )
    except (Exception, SystemExit) as exc:
        result.update(
            {
                "ok": False,
                "status": "error",
                "error_type": type(exc).__name__,
                "error_message": str(exc),
                "traceback": traceback.format_exc(),
            }
        )
    finally:
        result["stdout"] = _truncate_output(stdout_buf.getvalue())
        result["stderr"] = _truncate_output(stderr_buf.getvalue())

    return result


def main() -> int:
    real_stdout = sys.stdout
    try:
        raw_input = sys.stdin.read()
        payload = json.loads(raw_input)
        output = execute_payload(payload)
    except Exception as exc:
        output = {
            "ok": False,
            "status": "error",
            "return_value": None,
            "return_type": None,
            "error_type": type(exc).__name__,
            "error_message": f"Harness protocol error: {exc}",
            "traceback": traceback.format_exc(),
            "stdout": "",
            "stderr": "",
        }
    real_stdout.write(json.dumps(output))
    real_stdout.write("\n")
    real_stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
