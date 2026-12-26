"""Deterministic `--no-llm` baseline mode using fixed risky dates, time zones, and invariants."""

from __future__ import annotations

from typing import Any

from expiry.oracles import (
    METAMORPHIC_TIMEZONES,
    OracleFinding,
    OracleReport,
    check_oracle_a,
    check_oracle_b,
    check_oracle_c,
    check_oracle_d,
    check_oracle_e,
)
from expiry.sandbox import DockerSandboxRunner, SandboxRequest
from expiry.tasks.schema import InvariantSpec, TaskCase

FIXED_RISKY_DATES: tuple[str, ...] = (
    "2027-06-30T20:00:00+00:00",
    "2027-12-31T23:30:00+00:00",
    "2028-02-29T12:00:00+00:00",
    "2028-03-12T08:00:00+00:00",
    "2028-11-05T08:00:00+00:00",
    "2038-01-19T03:14:07+00:00",
    "2100-02-28T23:30:00+00:00",
)

FIXED_TIMEZONES: tuple[str, ...] = METAMORPHIC_TIMEZONES


def build_baseline_cases(
    args: list[Any] | None = None,
    kwargs: dict[str, Any] | None = None,
    dates: tuple[str, ...] = FIXED_RISKY_DATES,
) -> list[TaskCase]:
    """Build deterministic test cases across the fixed risky-date list."""
    return [
        TaskCase(
            name=f"baseline_{idx + 1}",
            args=list(args or []),
            kwargs=dict(kwargs or {}),
            frozen_time=ts,
            tz="UTC",
        )
        for idx, ts in enumerate(dates)
    ]


def run_no_llm_baseline(
    code: str,
    entrypoint: str,
    *,
    args: list[Any] | None = None,
    kwargs: dict[str, Any] | None = None,
    dates: tuple[str, ...] = FIXED_RISKY_DATES,
    tz_invariant: bool = True,
    invariants: list[InvariantSpec] | None = None,
    reference_code: str | None = None,
    expected_type: str | None = None,
    sandbox_runner: DockerSandboxRunner | None = None,
) -> OracleReport:
    """Execute the deterministic rule-only baseline with zero LLM involvement."""
    sandbox = sandbox_runner or DockerSandboxRunner()
    cases = build_baseline_cases(args=args, kwargs=kwargs, dates=dates)
    invs = invariants or []
    findings: list[OracleFinding] = []
    warnings = check_oracle_e(code)
    inconclusive = False

    for idx, case in enumerate(cases):
        cand_res = sandbox.run(
            SandboxRequest(
                code=code,
                func_name=entrypoint,
                args=case.args,
                kwargs=case.kwargs,
                frozen_time=case.frozen_time,
                tz=case.tz,
                check_determinism=(idx == 0),
            )
        )
        if cand_res.status == "inconclusive":
            inconclusive = True

        inferred_type = expected_type
        if reference_code is not None:
            ref_res = sandbox.run(
                SandboxRequest(
                    code=reference_code,
                    func_name=entrypoint,
                    args=case.args,
                    kwargs=case.kwargs,
                    frozen_time=case.frozen_time,
                    tz=case.tz,
                )
            )
            inferred_type = inferred_type or ref_res.return_type
            findings.append(check_oracle_a(cand_res, inferred_type, case))
            findings.append(check_oracle_b(cand_res, ref_res, case))
        else:
            findings.append(check_oracle_a(cand_res, inferred_type, case))

        if invs:
            findings.extend(check_oracle_c(cand_res, invs, case))

    if tz_invariant and cases and not inconclusive:
        findings.append(
            check_oracle_d(code, entrypoint, cases[0], sandbox, timezones=FIXED_TIMEZONES)
        )

    hard_failures = [f for f in findings if not f.is_warning and not f.passed]
    dated = [f for f in hard_failures if f.frozen_time]
    earliest = (
        min(dated, key=lambda f: f.frozen_time or "")
        if dated
        else (hard_failures[0] if hard_failures else None)
    )
    passed = len(hard_failures) == 0 and not inconclusive
    verdict = "inconclusive" if inconclusive else ("pass" if passed else "fail")
    return OracleReport(
        task_id=f"baseline_{entrypoint}",
        passed=passed,
        verdict=verdict,
        findings=findings,
        warnings=warnings,
        earliest_failure=earliest,
    )
