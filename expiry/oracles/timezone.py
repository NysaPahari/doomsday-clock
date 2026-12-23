"""Oracle D: metamorphic time-zone invariance check."""

from __future__ import annotations

from typing import Any

from expiry.oracles.models import OracleFinding
from expiry.sandbox import DockerSandboxRunner, SandboxRequest
from expiry.tasks.schema import TaskCase

METAMORPHIC_TIMEZONES: tuple[str, ...] = (
    "UTC",
    "Asia/Kolkata",
    "America/Los_Angeles",
    "Pacific/Kiritimati",
)


def check_oracle_d(
    code: str,
    entrypoint: str,
    case: TaskCase,
    runner: DockerSandboxRunner,
    timezones: tuple[str, ...] = METAMORPHIC_TIMEZONES,
) -> OracleFinding:
    """Oracle D: verify outputs are invariant across representative time zones."""
    results_by_tz: dict[str, dict[str, Any]] = {}
    signatures: set[tuple[str | None, str]] = set()
    failures: list[str] = []

    for tz_name in timezones:
        res = runner.run(
            SandboxRequest(
                code=code,
                func_name=entrypoint,
                args=case.args,
                kwargs=case.kwargs,
                frozen_time=case.frozen_time,
                tz=tz_name,
            )
        )
        results_by_tz[tz_name] = {
            "ok": res.ok,
            "return_type": res.return_type,
            "return_value": res.return_value,
            "error_type": res.error_type,
            "error_message": res.error_message,
        }
        if not res.ok:
            failures.append(f"{tz_name}: {res.error_type}: {res.error_message}")
        else:
            signatures.add((res.return_type, repr(res.return_value)))

    if failures:
        return OracleFinding(
            oracle="D",
            passed=False,
            case_name=case.name,
            frozen_time=case.frozen_time,
            tz=",".join(timezones),
            message=f"Time-zone execution failed: {'; '.join(failures)}",
            details={"results_by_tz": results_by_tz},
        )

    if len(signatures) > 1:
        summary = ", ".join(
            f"{tz_name}={info['return_value']!r}" for tz_name, info in results_by_tz.items()
        )
        return OracleFinding(
            oracle="D",
            passed=False,
            case_name=case.name,
            frozen_time=case.frozen_time,
            tz=",".join(timezones),
            message=f"Output varies across time zones: {summary}",
            details={"results_by_tz": results_by_tz},
        )

    return OracleFinding(
        oracle="D",
        passed=True,
        case_name=case.name,
        frozen_time=case.frozen_time,
        tz=",".join(timezones),
        message="Output is invariant across all metamorphic time zones",
        details={"results_by_tz": results_by_tz},
    )
