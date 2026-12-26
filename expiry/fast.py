"""Cheap `--fast` (baseline + <=1 LLM call/sample) and `--no-llm` file check CLI."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from expiry.analyzer import _infer_entrypoint
from expiry.baseline import run_no_llm_baseline
from expiry.explainer import explain_failure
from expiry.llm import DiskLLMCache, LLMMode, LLMProvider, get_llm_mode
from expiry.sandbox import DockerSandboxRunner


class FastCheckResult(BaseModel):
    """Structured result for `python -m expiry check` (`--no-llm` or `--fast`)."""

    file: str
    entrypoint: str
    check_mode: Literal["no-llm", "fast"]
    passed: bool
    earliest_failing_date: str | None = None
    failed_oracles: list[str] = Field(default_factory=list)
    impact: str | None = None
    llm_calls_made: int = 0
    wall_time_ms: int = 0


def run_check_file(
    file_path: str | Path,
    *,
    entrypoint: str | None = None,
    args: list[Any] | None = None,
    kwargs: dict[str, Any] | None = None,
    no_llm: bool = False,
    fast: bool = False,
    mode: LLMMode | None = None,
    provider: LLMProvider | None = None,
    cache: DiskLLMCache | None = None,
    sandbox_runner: DockerSandboxRunner | None = None,
) -> FastCheckResult:
    """Check a Python file using the deterministic baseline (`--no-llm`) or `--fast` (+1 LLM call).

    In `--no-llm` mode, makes 0 LLM calls.
    In `--fast` mode, runs the deterministic baseline and makes at most 1 LLM call
    (a single grounded impact explanation for the earliest failure, if any).
    """
    t0 = time.monotonic()
    path = Path(file_path)
    code = path.read_text(encoding="utf-8")
    resolved_entry = entrypoint or _infer_entrypoint(code)

    report = run_no_llm_baseline(
        code,
        resolved_entry,
        args=args or [],
        kwargs=kwargs or {},
        sandbox_runner=sandbox_runner,
    )
    failed_oracles = sorted(
        {f.oracle for f in report.findings if not f.is_warning and not f.passed}
    )
    earliest = report.earliest_failure
    earliest_date = earliest.frozen_time if earliest is not None else None

    impact: str | None = None
    llm_calls = 0
    check_mode: Literal["no-llm", "fast"] = "no-llm" if no_llm else "fast"

    if not no_llm and not report.passed and earliest is not None:
        resolved_mode = get_llm_mode(mode)
        impact = explain_failure(
            resolved_entry,
            oracle=earliest.oracle,
            frozen_time=earliest.frozen_time,
            error_message=earliest.message,
            allowed_values=[code, *(args or []), *(kwargs or {}).values()],
            provider=provider,
            mode=resolved_mode,
            cache=cache,
        )
        llm_calls = 1

    wall_ms = int((time.monotonic() - t0) * 1000)
    return FastCheckResult(
        file=str(path),
        entrypoint=resolved_entry,
        check_mode=check_mode,
        passed=report.passed,
        earliest_failing_date=earliest_date,
        failed_oracles=failed_oracles,
        impact=impact,
        llm_calls_made=llm_calls,
        wall_time_ms=wall_ms,
    )


def check_main(args: Any) -> int:
    """CLI handler for `python -m expiry check <file>`."""
    use_no_llm = bool(getattr(args, "no_llm", False))
    use_fast = bool(getattr(args, "fast", False)) or not use_no_llm
    cache = DiskLLMCache(args.cache_dir) if getattr(args, "cache_dir", None) else None
    result = run_check_file(
        args.file,
        entrypoint=getattr(args, "entrypoint", None),
        no_llm=use_no_llm,
        fast=use_fast,
        mode=getattr(args, "mode", None),
        cache=cache,
    )
    if getattr(args, "json_output", False):
        print(json.dumps(result.model_dump(mode="json"), indent=2))
    else:
        status = "PASS" if result.passed else "FAIL"
        print(
            f"[{status}] {result.file}::{result.entrypoint} "
            f"(mode={result.check_mode}, llm_calls={result.llm_calls_made}, "
            f"wall={result.wall_time_ms}ms)"
        )
        if not result.passed:
            print(f"  Earliest failing date: {result.earliest_failing_date or 'unknown'}")
            print(f"  Failed oracles: {', '.join(result.failed_oracles) or 'none'}")
            if result.impact:
                print(f"  Impact: {result.impact}")
    return 0 if result.passed else 1
