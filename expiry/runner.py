"""Generate-and-evaluate pipeline connecting LLM providers to Oracles A-E."""

from __future__ import annotations

import re
import time
from typing import Any, Literal

from pydantic import BaseModel, Field

from expiry.analyzer import AnalysisProposal, require_approved
from expiry.llm import (
    DEFAULT_BENCH_MAX_TOKENS,
    DEFAULT_BENCH_TEMPERATURE,
    DiskLLMCache,
    LLMMode,
    LLMProvider,
    get_bench_reasoning_effort,
)
from expiry.oracles import OracleFinding, OracleReport, run_oracles
from expiry.safety import AuditLogger
from expiry.sandbox import DockerSandboxRunner, SandboxRequest
from expiry.tasks.schema import InvariantSpec, TaskSpec

_CODE_FENCE_RE = re.compile(r"```(?:python|py)?\s*\n(.*?)```", re.DOTALL | re.IGNORECASE)

SYSTEM_PROMPT = (
    "You are a Python engineer. Return ONLY valid Python 3.11+ code implementing the "
    "requested function, with no explanation or surrounding prose."
)


def strip_code_fences(text: str) -> str:
    """Extract Python code from markdown code fences if present."""
    match = _CODE_FENCE_RE.search(text)
    if match:
        return match.group(1).strip()
    stripped = text.strip()
    if stripped.startswith("```"):
        lines = stripped.splitlines()
        if len(lines) >= 2 and lines[-1].strip() == "```":
            return "\n".join(lines[1:-1]).strip()
        if len(lines) >= 2:
            return "\n".join(lines[1:]).strip()
    return stripped


def build_generation_prompt(task: TaskSpec) -> str:
    """Build the deterministic code-generation prompt for a task."""
    return (
        f"Task: {task.title}\n"
        f"Entrypoint function: `{task.entrypoint}`\n\n"
        f"Specification:\n{task.prompt.strip()}\n\n"
        "Provide only the Python implementation."
    )


ResultStatus = Literal["pass", "fail", "generation_error"]


class EvaluationRecord(BaseModel):
    """Structured result for one generated sample evaluated against a task."""

    task_id: str
    model: str
    provider: str
    sample_index: int = 0
    cache_key: str
    cached: bool = False
    mode: LLMMode
    code: str
    status: ResultStatus | None = None
    passed: bool
    failed_oracles: list[str] = Field(default_factory=list)
    earliest_failing_date: str | None = None
    generation_error: str | None = None
    usage: dict[str, Any] | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    llm_latency_ms: int = 0
    sandbox_latency_ms: int = 0
    wall_time_ms: int = 0
    repair_attempted: bool = False
    repair_succeeded: bool | None = None
    report: OracleReport

    def resolved_status(self) -> ResultStatus:
        """Return normalized status (`pass`, `fail`, or `generation_error`)."""
        if self.status is not None:
            return self.status
        if self.generation_error or not self.code.strip():
            return "generation_error"
        return "pass" if self.passed else "fail"


def evaluate_task_with_llm(
    task: TaskSpec,
    provider: LLMProvider,
    *,
    sample_index: int = 0,
    mode: LLMMode | None = None,
    cache: DiskLLMCache | None = None,
    sandbox_runner: DockerSandboxRunner | None = None,
    temperature: float = DEFAULT_BENCH_TEMPERATURE,
    reasoning_effort: str | None = None,
) -> EvaluationRecord:
    """Generate code for `task` via `provider`, strip fences, and run Oracles A-E."""
    prompt = build_generation_prompt(task)
    effort = reasoning_effort if reasoning_effort is not None else get_bench_reasoning_effort()
    t_start = time.monotonic()
    t_llm = time.monotonic()
    response = provider.generate(
        prompt,
        system_prompt=SYSTEM_PROMPT,
        temperature=temperature,
        max_tokens=DEFAULT_BENCH_MAX_TOKENS,
        reasoning_effort=effort,
        params={
            "task_id": task.id,
            "entrypoint": task.entrypoint,
            "sample_index": sample_index,
        },
        mode=mode,
        cache=cache,
    )
    llm_ms = int((time.monotonic() - t_llm) * 1000)
    if llm_ms == 0 and response.latency_ms and not response.cached:
        llm_ms = response.latency_ms

    in_tok = response.input_tokens or 0
    out_tok = response.output_tokens or 0
    if (in_tok == 0 and out_tok == 0) and isinstance(response.usage, dict):
        in_tok = int(response.usage.get("prompt_tokens") or response.usage.get("input_tokens") or 0)
        out_tok = int(
            response.usage.get("completion_tokens") or response.usage.get("output_tokens") or 0
        )

    code = strip_code_fences(response.content)
    if response.blocked_or_empty or not code.strip():
        reason = (
            f"Empty or blocked LLM response (finish_reason={response.finish_reason!r})"
            if response.finish_reason
            else "Empty or blocked LLM response"
        )
        finding = OracleFinding(
            oracle="A",
            passed=False,
            case_name="generation",
            message=reason,
            details={"finish_reason": response.finish_reason},
        )
        report = OracleReport(
            task_id=task.id,
            passed=False,
            findings=[finding],
            warnings=[],
            earliest_failure=finding,
        )
        return EvaluationRecord(
            task_id=task.id,
            model=provider.model,
            provider=provider.provider_name,
            sample_index=sample_index,
            cache_key=response.cache_key,
            cached=response.cached,
            mode=response.mode,
            code="",
            status="generation_error",
            passed=False,
            failed_oracles=[],
            earliest_failing_date=None,
            generation_error=reason,
            usage=response.usage,
            input_tokens=in_tok,
            output_tokens=out_tok,
            llm_latency_ms=llm_ms,
            sandbox_latency_ms=0,
            wall_time_ms=int((time.monotonic() - t_start) * 1000),
            report=report,
        )

    t_sb = time.monotonic()
    report = run_oracles(task, code, runner=sandbox_runner)
    sandbox_ms = int((time.monotonic() - t_sb) * 1000)
    wall_ms = int((time.monotonic() - t_start) * 1000)
    failed_oracles = sorted(
        {f.oracle for f in report.findings if not f.is_warning and not f.passed}
    )
    earliest_date = (
        report.earliest_failure.frozen_time if report.earliest_failure is not None else None
    )
    return EvaluationRecord(
        task_id=task.id,
        model=provider.model,
        provider=provider.provider_name,
        sample_index=sample_index,
        cache_key=response.cache_key,
        cached=response.cached,
        mode=response.mode,
        code=code,
        status="pass" if report.passed else "fail",
        passed=report.passed,
        failed_oracles=failed_oracles,
        earliest_failing_date=earliest_date,
        generation_error=None,
        usage=response.usage,
        input_tokens=in_tok,
        output_tokens=out_tok,
        llm_latency_ms=llm_ms,
        sandbox_latency_ms=sandbox_ms,
        wall_time_ms=wall_ms,
        report=report,
    )


class DateScanResult(BaseModel):
    """Outcome of a single-process daily scan from `scan_start` to `scan_end`."""

    passed: bool
    earliest_failing_date: str | None = None
    failed_oracle: str | None = None
    reason: str
    dates_checked: int = 0
    runner: str = "docker"


def scan_earliest_failure(
    code: str,
    entrypoint: str,
    *,
    args: list[Any] | None = None,
    kwargs: dict[str, Any] | None = None,
    tz: str = "UTC",
    scan_start: str = "2027-01-01",
    scan_end: str = "2040-12-31",
    expected_type: str | None = None,
    reference_code: str | None = None,
    invariants: list[InvariantSpec] | None = None,
    proposal: AnalysisProposal | None = None,
    sandbox_runner: DockerSandboxRunner | None = None,
    audit_logger: AuditLogger | None = None,
) -> DateScanResult:
    """Scan daily dates in one sandbox process to find the earliest failing date."""
    if proposal is not None:
        require_approved(proposal)

    sandbox = sandbox_runner or DockerSandboxRunner()
    req = SandboxRequest(
        code=code,
        func_name=entrypoint,
        args=args or [],
        kwargs=kwargs or {},
        tz=tz,
        mode="scan",
        scan_start=scan_start,
        scan_end=scan_end,
        expected_type=expected_type,
        reference_code=reference_code,
        invariants=[i.model_dump() for i in (invariants or [])],
    )
    res = sandbox.run(req)
    if not res.ok or not isinstance(res.return_value, dict):
        scan_result = DateScanResult(
            passed=False,
            earliest_failing_date=None,
            failed_oracle="A",
            reason=f"{res.error_type or 'SandboxError'}: {res.error_message or 'Scan failed'}",
            dates_checked=0,
            runner=res.runner,
        )
    else:
        payload = res.return_value
        scan_result = DateScanResult(
            passed=bool(payload.get("passed", False)),
            earliest_failing_date=payload.get("earliest_failing_date"),
            failed_oracle=payload.get("failed_oracle"),
            reason=str(payload.get("reason", "")),
            dates_checked=int(payload.get("dates_checked", 0)),
            runner=res.runner,
        )

    if audit_logger is not None:
        audit_logger.record(
            "scan_executed",
            actor="runner",
            details={
                "entrypoint": entrypoint,
                "scan_start": scan_start,
                "scan_end": scan_end,
                "passed": scan_result.passed,
                "earliest_failing_date": scan_result.earliest_failing_date,
                "dates_checked": scan_result.dates_checked,
            },
        )
    return scan_result
