"""Oracles A (crash/timeout/type) and B (differential vs reference)."""

from __future__ import annotations

from expiry.oracles.models import OracleFinding
from expiry.sandbox.models import SandboxResult
from expiry.tasks.schema import TaskCase


def check_oracle_a(
    result: SandboxResult,
    expected_type: str | None,
    case: TaskCase,
) -> OracleFinding:
    """Oracle A: fail on crash, timeout, or wrong return type."""
    if result.status == "timeout":
        return OracleFinding(
            oracle="A",
            passed=False,
            case_name=case.name,
            frozen_time=case.frozen_time,
            tz=case.tz,
            message=result.error_message or "Execution timed out",
            details={"status": result.status, "error_type": result.error_type},
        )

    if not result.ok or result.status != "ok":
        return OracleFinding(
            oracle="A",
            passed=False,
            case_name=case.name,
            frozen_time=case.frozen_time,
            tz=case.tz,
            message=f"{result.error_type or 'Error'}: {result.error_message or 'Execution failed'}",
            details={"status": result.status, "error_type": result.error_type},
        )

    if expected_type is not None and result.return_type != expected_type:
        return OracleFinding(
            oracle="A",
            passed=False,
            case_name=case.name,
            frozen_time=case.frozen_time,
            tz=case.tz,
            message=f"Expected return type {expected_type!r}, got {result.return_type!r}",
            details={"expected_type": expected_type, "actual_type": result.return_type},
        )

    return OracleFinding(
        oracle="A",
        passed=True,
        case_name=case.name,
        frozen_time=case.frozen_time,
        tz=case.tz,
        message="Execution succeeded with expected type",
        details={"return_type": result.return_type},
    )


def check_oracle_b(
    candidate: SandboxResult,
    reference: SandboxResult,
    case: TaskCase,
) -> OracleFinding:
    """Oracle B: differential check against the hand-written reference solution."""
    if not reference.ok:
        raise RuntimeError(
            f"Reference solution failed on case {case.name!r}: "
            f"{reference.error_type}: {reference.error_message}"
        )

    if not candidate.ok:
        return OracleFinding(
            oracle="B",
            passed=False,
            case_name=case.name,
            frozen_time=case.frozen_time,
            tz=case.tz,
            message="Candidate did not complete; differential comparison failed",
            details={"candidate_status": candidate.status},
        )

    # Compare both type and value so bool/int (True == 1) cannot alias.
    matches = (
        candidate.return_type == reference.return_type
        and candidate.return_value == reference.return_value
    )
    if not matches:
        return OracleFinding(
            oracle="B",
            passed=False,
            case_name=case.name,
            frozen_time=case.frozen_time,
            tz=case.tz,
            message=(
                f"Output mismatch: expected {reference.return_value!r} "
                f"({reference.return_type}), got {candidate.return_value!r} "
                f"({candidate.return_type})"
            ),
            details={
                "expected_value": reference.return_value,
                "expected_type": reference.return_type,
                "actual_value": candidate.return_value,
                "actual_type": candidate.return_type,
            },
        )

    return OracleFinding(
        oracle="B",
        passed=True,
        case_name=case.name,
        frozen_time=case.frozen_time,
        tz=case.tz,
        message="Output matches reference solution",
        details={"value": candidate.return_value, "type": candidate.return_type},
    )
