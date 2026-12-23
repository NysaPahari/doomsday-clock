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


def execute_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Execute a target function inside an optional frozen-time context."""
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
        result["stdout"] = stdout_buf.getvalue()
        result["stderr"] = stderr_buf.getvalue()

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
