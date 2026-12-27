"""LLM-assisted code repair with held-out retesting and human approval gate."""

from __future__ import annotations

import datetime as dt
import uuid
from pathlib import Path

from pydantic import BaseModel

from expiry.llm import (
    DEFAULT_HELPER_TEMPERATURE,
    DiskLLMCache,
    LLMMode,
    LLMProvider,
    MockLLMProvider,
    build_provider,
    get_helper_model,
    get_llm_mode,
)
from expiry.oracles import OracleReport, run_oracles
from expiry.runner import strip_code_fences
from expiry.safety import AuditLogger, scrub_secrets
from expiry.sandbox import DockerSandboxRunner
from expiry.tasks.schema import TaskCase, TaskSpec

HELD_OUT_DATES: tuple[str, ...] = (
    "2029-12-31T23:45:00+00:00",
    "2032-02-29T23:30:00+00:00",
    "2038-01-19T03:15:00+00:00",
)

FIXER_SYSTEM_PROMPT = (
    "You are a Python engineer fixing a date/time bug. Return ONLY valid Python 3.11+ code "
    "implementing the requested function, with no explanation or surrounding prose."
)


class FixApprovalRequiredError(PermissionError):
    """Raised when attempting to apply an unapproved fix proposal."""


class FixProposal(BaseModel):
    """Proposed repair evaluated on both original and held-out cases."""

    proposal_id: str
    task_id: str
    original_code: str
    proposed_code: str
    original_report: OracleReport
    held_out_report: OracleReport
    passed_original: bool
    passed_held_out: bool
    repair_succeeded: bool
    approved: bool = False
    approved_by: str | None = None
    approved_at: str | None = None


def build_fixer_prompt(task: TaskSpec, failing_code: str, report: OracleReport) -> str:
    """Build a fixer prompt from ONLY the failing code and failing cases.

    Never includes `task.reference_solution`.
    """
    clean_code = scrub_secrets(failing_code)
    failing_findings = [f for f in report.findings if not f.is_warning and not f.passed]
    lines = [
        f"Task: {task.title}",
        f"Entrypoint: `{task.entrypoint}`",
        f"Specification:\n{task.prompt.strip()}",
        "",
        "Failing implementation:",
        f"```python\n{clean_code}\n```",
        "",
        "Failing cases:",
    ]
    for finding in failing_findings:
        when = finding.frozen_time or "unspecified-time"
        tz = finding.tz or "UTC"
        case_label = finding.case_name or "case"
        lines.append(
            f"- [{case_label}] Oracle {finding.oracle} @ {when} ({tz}): "
            f"{scrub_secrets(finding.message)}"
        )
    lines.append("\nProvide only the fixed Python implementation.")
    return "\n".join(lines)


def build_held_out_cases(task: TaskSpec) -> list[TaskCase]:
    """Construct held-out date cases unseen by the fixer prompt."""
    template = task.cases[0]
    existing_times = {c.frozen_time for c in task.cases if c.frozen_time}
    held_out: list[TaskCase] = []
    for idx, ts in enumerate(HELD_OUT_DATES):
        if ts in existing_times:
            continue
        held_out.append(
            TaskCase(
                name=f"held_out_{idx + 1}",
                args=list(template.args),
                kwargs=dict(template.kwargs),
                frozen_time=ts,
                tz=template.tz,
                expected_type=template.expected_type,
            )
        )
    if not held_out:
        held_out.append(
            TaskCase(
                name="held_out_fallback",
                args=list(template.args),
                kwargs=dict(template.kwargs),
                frozen_time="2036-02-29T23:30:00+00:00",
                tz=template.tz,
                expected_type=template.expected_type,
            )
        )
    return held_out


def propose_fix(
    task: TaskSpec,
    failing_code: str,
    initial_report: OracleReport,
    *,
    provider: LLMProvider | None = None,
    mode: LLMMode | None = None,
    cache: DiskLLMCache | None = None,
    sandbox_runner: DockerSandboxRunner | None = None,
    held_out_cases: list[TaskCase] | None = None,
    audit_logger: AuditLogger | None = None,
) -> FixProposal:
    """Ask the LLM to repair `failing_code` and retest on original + held-out cases."""
    resolved_mode = get_llm_mode(mode)
    if provider is not None:
        llm = provider
    elif resolved_mode == "mock":
        llm = MockLLMProvider(model="mock-fixer")
    else:
        llm = build_provider(get_helper_model())
    prompt = build_fixer_prompt(task, failing_code, initial_report)

    response = llm.generate(
        prompt,
        system_prompt=FIXER_SYSTEM_PROMPT,
        temperature=DEFAULT_HELPER_TEMPERATURE,
        params={
            "kind": "fix_proposal",
            "task_id": task.id,
            "entrypoint": task.entrypoint,
        },
        mode=resolved_mode,
        cache=cache,
    )
    proposed_code = strip_code_fences(response.content)

    sandbox = sandbox_runner or DockerSandboxRunner()
    original_report = run_oracles(task, proposed_code, runner=sandbox)

    held_out_task = task.model_copy(
        update={
            "id": f"{task.id}__held_out",
            "cases": held_out_cases if held_out_cases is not None else build_held_out_cases(task),
        }
    )
    held_out_report = run_oracles(held_out_task, proposed_code, runner=sandbox)

    passed_original = original_report.passed
    passed_held_out = held_out_report.passed
    proposal = FixProposal(
        proposal_id=uuid.uuid4().hex[:12],
        task_id=task.id,
        original_code=failing_code,
        proposed_code=proposed_code,
        original_report=original_report,
        held_out_report=held_out_report,
        passed_original=passed_original,
        passed_held_out=passed_held_out,
        repair_succeeded=passed_original and passed_held_out,
        approved=False,
    )

    if audit_logger is not None:
        audit_logger.record(
            "fix_proposed",
            actor="fixer",
            details={
                "proposal_id": proposal.proposal_id,
                "task_id": task.id,
                "passed_original": passed_original,
                "passed_held_out": passed_held_out,
                "repair_succeeded": proposal.repair_succeeded,
            },
        )
    return proposal


def approve_fix(
    proposal: FixProposal,
    *,
    approved_by: str = "human",
    audit_logger: AuditLogger | None = None,
) -> FixProposal:
    """Explicitly approve a `FixProposal` and record the approval in the audit log."""
    approved = proposal.model_copy(
        update={
            "approved": True,
            "approved_by": approved_by,
            "approved_at": dt.datetime.now(dt.UTC).isoformat(),
        }
    )
    if audit_logger is not None:
        audit_logger.record(
            "fix_approved",
            actor=approved_by,
            details={
                "proposal_id": approved.proposal_id,
                "task_id": approved.task_id,
                "repair_succeeded": approved.repair_succeeded,
            },
        )
    return approved


def summarize_repair_attempts(attempts: list[dict[str, object]]) -> dict[str, object]:
    """Normalize repair experiment rows, marking quota/generation errors as `not run (quota)`.

    Quota or generation-error attempts are preserved in the returned `attempts` list
    but excluded from `completed_attempts`, `succeeded_attempts`, and `success_rate`.
    """
    normalized: list[dict[str, object]] = []
    completed = 0
    succeeded = 0
    not_run_quota = 0

    for row in attempts:
        copy_row = dict(row)
        raw_status = str(copy_row.get("status", "")).strip().lower()
        if raw_status.startswith("http_") or raw_status in {
            "generation_error",
            "quota_error",
            "not run (quota)",
        }:
            copy_row["status"] = "not run (quota)"
            copy_row["passed_original"] = None
            copy_row["passed_held_out"] = None
            copy_row["repair_succeeded"] = None
            not_run_quota += 1
        else:
            completed += 1
            if copy_row.get("repair_succeeded") is True:
                succeeded += 1
        normalized.append(copy_row)

    return {
        "completed_attempts": completed,
        "succeeded_attempts": succeeded,
        "not_run_quota_attempts": not_run_quota,
        "success_rate": round(succeeded / completed, 4) if completed > 0 else None,
        "attempts": normalized,
    }


def apply_fix(
    proposal: FixProposal,
    target_path: str | Path | None = None,
    *,
    audit_logger: AuditLogger | None = None,
) -> str:
    """Apply an approved fix (writing `target_path` if given); refuse if unapproved."""
    if not proposal.approved:
        raise FixApprovalRequiredError(
            f"Fix proposal {proposal.proposal_id!r} must be approved before applying."
        )
    if target_path is not None:
        path = Path(target_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(proposal.proposed_code, encoding="utf-8")
    if audit_logger is not None:
        audit_logger.record(
            "fix_applied",
            actor=proposal.approved_by or "human",
            details={
                "proposal_id": proposal.proposal_id,
                "task_id": proposal.task_id,
                "target_path": str(target_path) if target_path is not None else None,
            },
        )
    return proposal.proposed_code
