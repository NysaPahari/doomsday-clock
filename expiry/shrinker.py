"""Input shrinker and minimal replayable failure persistence."""

from __future__ import annotations

import datetime as dt
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from expiry.oracles import OracleReport, check_oracle_a, check_oracle_b, check_oracle_c
from expiry.safety import AuditLogger
from expiry.sandbox import DockerSandboxRunner, SandboxRequest
from expiry.tasks.schema import InvariantSpec, TaskCase

DEFAULT_REPORTS_DIR = Path("results") / "reports"


class ReplayCase(BaseModel):
    """Minimal replayable failing case stored inside a `ReplayReport`."""

    case_id: str
    code: str
    entrypoint: str
    args: list[Any] = Field(default_factory=list)
    kwargs: dict[str, Any] = Field(default_factory=dict)
    frozen_time: str | None = None
    tz: str = "UTC"
    expected_type: str | None = None
    reference_code: str | None = None
    invariants: list[InvariantSpec] = Field(default_factory=list)


class ReplayReport(BaseModel):
    """Collection of minimal replayable failing cases."""

    report_id: str
    created_at: str = Field(default_factory=lambda: dt.datetime.now(dt.UTC).isoformat())
    cases: list[ReplayCase] = Field(default_factory=list)


def save_replay_report(
    report: ReplayReport,
    reports_dir: str | Path | None = None,
) -> Path:
    """Persist a `ReplayReport` as JSON under `reports_dir/<report_id>.json`."""
    base = Path(reports_dir) if reports_dir is not None else DEFAULT_REPORTS_DIR
    base.mkdir(parents=True, exist_ok=True)
    path = base / f"{report.report_id}.json"
    path.write_text(json.dumps(report.model_dump(mode="json"), indent=2), encoding="utf-8")
    return path


def load_replay_report(
    report_id: str,
    reports_dir: str | Path | None = None,
) -> ReplayReport:
    """Load a saved `ReplayReport` by `report_id`."""
    base = Path(reports_dir) if reports_dir is not None else DEFAULT_REPORTS_DIR
    path = base / f"{report_id}.json"
    if not path.is_file():
        raise FileNotFoundError(f"Replay report {report_id!r} not found at {path}")
    return ReplayReport.model_validate_json(path.read_text(encoding="utf-8"))


def _evaluate_once(
    *,
    code: str,
    entrypoint: str,
    args: list[Any],
    kwargs: dict[str, Any],
    frozen_time: str | None,
    tz: str,
    expected_type: str | None,
    reference_code: str | None,
    invariants: list[InvariantSpec],
    sandbox: DockerSandboxRunner,
) -> OracleReport:
    case = TaskCase(
        name="replay",
        args=args,
        kwargs=kwargs,
        frozen_time=frozen_time,
        tz=tz,
        expected_type=expected_type,
    )
    cand_res = sandbox.run(
        SandboxRequest(
            code=code,
            func_name=entrypoint,
            args=args,
            kwargs=kwargs,
            frozen_time=frozen_time,
            tz=tz,
        )
    )
    findings = []
    if reference_code is not None:
        ref_res = sandbox.run(
            SandboxRequest(
                code=reference_code,
                func_name=entrypoint,
                args=args,
                kwargs=kwargs,
                frozen_time=frozen_time,
                tz=tz,
            )
        )
        inferred_type = expected_type or ref_res.return_type
        findings.append(check_oracle_a(cand_res, inferred_type, case))
        findings.append(check_oracle_b(cand_res, ref_res, case))
    else:
        findings.append(check_oracle_a(cand_res, expected_type, case))

    if invariants:
        findings.extend(check_oracle_c(cand_res, invariants, case))

    hard_failures = [f for f in findings if not f.is_warning and not f.passed]
    return OracleReport(
        task_id=entrypoint,
        passed=len(hard_failures) == 0,
        findings=findings,
        warnings=[],
        earliest_failure=hard_failures[0] if hard_failures else None,
    )


def _shrink_value(value: Any, still_fails: Callable[[Any], bool]) -> Any:
    """Shrink a single JSON-compatible value while `still_fails` remains True."""
    if isinstance(value, bool) or value is None:
        return value

    if isinstance(value, int):
        if value == 0:
            return 0
        if still_fails(0):
            return 0
        cur = value
        while abs(cur) > 1:
            candidate = cur // 2 if cur > 0 else -((-cur) // 2)
            if candidate == cur or not still_fails(candidate):
                break
            cur = candidate
        step = -1 if cur > 0 else 1
        while abs(cur) > 1 and still_fails(cur + step):
            cur += step
        return cur

    if isinstance(value, str):
        if value == "":
            return ""
        if still_fails(""):
            return ""
        cur_s = value
        while len(cur_s) > 1:
            half = cur_s[: len(cur_s) // 2]
            if half and still_fails(half):
                cur_s = half
            else:
                break
        return cur_s

    if isinstance(value, list):
        if not value:
            return []
        if still_fails([]):
            return []
        cur_list = list(value)
        idx = 0
        while idx < len(cur_list) and len(cur_list) > 1:
            reduced = cur_list[:idx] + cur_list[idx + 1 :]
            if still_fails(reduced):
                cur_list = reduced
            else:
                idx += 1
        for i, elem in enumerate(cur_list):
            cur_list[i] = _shrink_value(
                elem,
                lambda cand, pos=i, base=cur_list: still_fails(
                    [*base[:pos], cand, *base[pos + 1 :]]
                ),
            )
        return cur_list

    if isinstance(value, dict):
        cur_dict = dict(value)
        for key in list(cur_dict):
            reduced = {k: v for k, v in cur_dict.items() if k != key}
            if still_fails(reduced):
                cur_dict = reduced
        return cur_dict

    return value


def shrink_failing_input(
    code: str,
    entrypoint: str,
    args: list[Any],
    kwargs: dict[str, Any] | None = None,
    *,
    frozen_time: str | None = None,
    tz: str = "UTC",
    expected_type: str | None = None,
    reference_code: str | None = None,
    invariants: list[InvariantSpec] | None = None,
    sandbox_runner: DockerSandboxRunner | None = None,
) -> tuple[list[Any], dict[str, Any]]:
    """Shrink `args` and `kwargs` to the smallest input that still fails."""
    sandbox = sandbox_runner or DockerSandboxRunner()
    invs = invariants or []
    cur_args = list(args)
    cur_kwargs = dict(kwargs or {})

    def _fails(a: list[Any], kw: dict[str, Any]) -> bool:
        report = _evaluate_once(
            code=code,
            entrypoint=entrypoint,
            args=a,
            kwargs=kw,
            frozen_time=frozen_time,
            tz=tz,
            expected_type=expected_type,
            reference_code=reference_code,
            invariants=invs,
            sandbox=sandbox,
        )
        return not report.passed

    if not _fails(cur_args, cur_kwargs):
        return cur_args, cur_kwargs

    for i, val in enumerate(cur_args):
        cur_args[i] = _shrink_value(
            val,
            lambda cand, pos=i: _fails([*cur_args[:pos], cand, *cur_args[pos + 1 :]], cur_kwargs),
        )

    cur_kwargs = _shrink_value(cur_kwargs, lambda cand: _fails(cur_args, cand))

    for key in list(cur_kwargs):
        cur_kwargs[key] = _shrink_value(
            cur_kwargs[key],
            lambda cand, k=key: _fails(cur_args, {**cur_kwargs, k: cand}),
        )

    return cur_args, cur_kwargs


def replay_case(
    report_id: str,
    case_id: str,
    *,
    reports_dir: str | Path | None = None,
    sandbox_runner: DockerSandboxRunner | None = None,
    audit_logger: AuditLogger | None = None,
) -> OracleReport:
    """Load a saved `ReplayReport` and re-execute `case_id` in the sandbox."""
    report = load_replay_report(report_id, reports_dir=reports_dir)
    target = next((c for c in report.cases if c.case_id == case_id), None)
    if target is None:
        raise KeyError(f"Case {case_id!r} not found in report {report_id!r}")

    sandbox = sandbox_runner or DockerSandboxRunner()
    oracle_report = _evaluate_once(
        code=target.code,
        entrypoint=target.entrypoint,
        args=target.args,
        kwargs=target.kwargs,
        frozen_time=target.frozen_time,
        tz=target.tz,
        expected_type=target.expected_type,
        reference_code=target.reference_code,
        invariants=target.invariants,
        sandbox=sandbox,
    )
    if audit_logger is not None:
        audit_logger.record(
            "replay_executed",
            actor="cli",
            details={
                "report_id": report_id,
                "case_id": case_id,
                "passed": oracle_report.passed,
            },
        )
    return oracle_report


def replay_main(args: Any) -> int:
    """CLI handler for `python -m expiry replay <report_id> <case_id>`."""
    oracle_report = replay_case(
        args.report_id,
        args.case_id,
        reports_dir=args.reports_dir,
    )
    status = "PASSED" if oracle_report.passed else "FAILED"
    print(f"Replay {args.report_id}/{args.case_id}: {status}")
    if oracle_report.earliest_failure is not None:
        ef = oracle_report.earliest_failure
        print(f"  Oracle {ef.oracle} ({ef.frozen_time}): {ef.message}")
    return 0 if oracle_report.passed else 1
