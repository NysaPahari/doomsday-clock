"""Combined oracle runner executing Oracles A-E for a task and candidate."""

from __future__ import annotations

from expiry.oracles.crash_diff import check_oracle_a, check_oracle_b
from expiry.oracles.invariants import check_oracle_c
from expiry.oracles.models import OracleFinding, OracleReport
from expiry.oracles.static_check import check_oracle_e
from expiry.oracles.timezone import check_oracle_d
from expiry.sandbox import DockerSandboxRunner, SandboxRequest
from expiry.tasks.schema import TaskSpec


def _pick_earliest_failure(failures: list[OracleFinding]) -> OracleFinding | None:
    if not failures:
        return None
    dated = [f for f in failures if f.frozen_time is not None]
    if dated:
        return min(dated, key=lambda f: f.frozen_time or "")
    return failures[0]


def run_oracles(
    task: TaskSpec,
    candidate_code: str,
    runner: DockerSandboxRunner | None = None,
) -> OracleReport:
    """Run Oracles A-E against `candidate_code` for `task`."""
    sandbox = runner or DockerSandboxRunner()
    findings: list[OracleFinding] = []
    warnings = check_oracle_e(candidate_code)
    inconclusive = False

    for idx, case in enumerate(task.cases):
        cand_res = sandbox.run(
            SandboxRequest(
                code=candidate_code,
                func_name=task.entrypoint,
                args=case.args,
                kwargs=case.kwargs,
                frozen_time=case.frozen_time,
                tz=case.tz,
                check_determinism=(idx == 0),
            )
        )
        if cand_res.status == "inconclusive":
            inconclusive = True
        ref_res = sandbox.run(
            SandboxRequest(
                code=task.reference_solution,
                func_name=task.entrypoint,
                args=case.args,
                kwargs=case.kwargs,
                frozen_time=case.frozen_time,
                tz=case.tz,
            )
        )

        expected_type = case.expected_type or task.expected_type or ref_res.return_type
        findings.append(check_oracle_a(cand_res, expected_type, case))
        findings.append(check_oracle_b(cand_res, ref_res, case))
        if task.invariants:
            findings.extend(check_oracle_c(cand_res, task.invariants, case))

    if task.tz_invariant and task.cases and not inconclusive:
        tz_cases = [c for c in task.cases if c.frozen_time is not None] or [task.cases[0]]
        for case in tz_cases:
            findings.append(check_oracle_d(candidate_code, task.entrypoint, case, sandbox))

    hard_failures = [f for f in findings if not f.is_warning and not f.passed]
    passed = len(hard_failures) == 0 and not inconclusive
    verdict = "inconclusive" if inconclusive else ("pass" if passed else "fail")
    return OracleReport(
        task_id=task.id,
        passed=passed,
        verdict=verdict,
        findings=findings,
        warnings=warnings,
        earliest_failure=_pick_earliest_failure(hard_failures),
    )
