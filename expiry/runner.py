"""Generate-and-evaluate pipeline connecting LLM providers to Oracles A-E."""

from __future__ import annotations

import re

from pydantic import BaseModel, Field

from expiry.llm import DiskLLMCache, LLMMode, LLMProvider
from expiry.oracles import OracleReport, run_oracles
from expiry.sandbox import DockerSandboxRunner
from expiry.tasks.schema import TaskSpec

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
    if stripped.startswith("```") and stripped.endswith("```"):
        lines = stripped.splitlines()
        if len(lines) >= 2:
            return "\n".join(lines[1:-1]).strip()
    return stripped


def build_generation_prompt(task: TaskSpec) -> str:
    """Build the deterministic code-generation prompt for a task."""
    return (
        f"Task: {task.title}\n"
        f"Entrypoint function: `{task.entrypoint}`\n\n"
        f"Specification:\n{task.prompt.strip()}\n\n"
        "Provide only the Python implementation."
    )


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
    passed: bool
    failed_oracles: list[str] = Field(default_factory=list)
    earliest_failing_date: str | None = None
    report: OracleReport


def evaluate_task_with_llm(
    task: TaskSpec,
    provider: LLMProvider,
    *,
    sample_index: int = 0,
    mode: LLMMode | None = None,
    cache: DiskLLMCache | None = None,
    sandbox_runner: DockerSandboxRunner | None = None,
) -> EvaluationRecord:
    """Generate code for `task` via `provider`, strip fences, and run Oracles A-E."""
    prompt = build_generation_prompt(task)
    response = provider.generate(
        prompt,
        system_prompt=SYSTEM_PROMPT,
        params={
            "task_id": task.id,
            "entrypoint": task.entrypoint,
            "sample_index": sample_index,
        },
        mode=mode,
        cache=cache,
    )
    code = strip_code_fences(response.content)
    report = run_oracles(task, code, runner=sandbox_runner)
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
        passed=report.passed,
        failed_oracles=failed_oracles,
        earliest_failing_date=earliest_date,
        report=report,
    )
