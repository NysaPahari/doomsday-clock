"""Cheap `--fast` (baseline + <=1 LLM call/sample) and `--no-llm` file check CLI."""

from __future__ import annotations

import ast
import json
import sys
import time
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from expiry.analyzer import _infer_entrypoint
from expiry.baseline import run_no_llm_baseline
from expiry.explainer import explain_failure
from expiry.llm import DiskLLMCache, LLMMode, LLMProvider, get_llm_mode
from expiry.oracles.invariants import INVARIANT_REGISTRY
from expiry.sandbox import DockerSandboxRunner
from expiry.tasks.schema import InvariantSpec

_STRUCTURAL_ERROR_TYPES: frozenset[str] = frozenset(
    {"EmptyCodeError", "SyntaxError", "AttributeError", "InputTooLargeError"}
)


class FastCheckResult(BaseModel):
    """Structured result for `python -m expiry check` (`--no-llm` or `--fast`)."""

    file: str
    entrypoint: str
    check_mode: Literal["no-llm", "fast"]
    passed: bool
    verdict: Literal["pass", "fail", "inconclusive"] = "pass"
    earliest_failing_date: str | None = None
    failed_oracles: list[str] = Field(default_factory=list)
    error_message: str | None = None
    impact: str | None = None
    llm_calls_made: int = 0
    wall_time_ms: int = 0


def _missing_required_args(
    code: str,
    entrypoint: str,
    args: list[Any],
    kwargs: dict[str, Any],
) -> list[str]:
    """Return required parameter names of `entrypoint` not covered by `args`/`kwargs`."""
    if not code or not code.strip():
        return []
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return []

    target: ast.FunctionDef | None = None
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == entrypoint:
            target = node
            break
    if target is None:
        return []

    pos_params = list(target.args.posonlyargs) + list(target.args.args)
    num_required_pos = len(pos_params) - len(target.args.defaults)
    posonly_names = {p.arg for p in target.args.posonlyargs}

    missing: list[str] = []
    for idx in range(num_required_pos):
        if idx < len(args):
            continue
        name = pos_params[idx].arg
        if name not in posonly_names and name in kwargs:
            continue
        missing.append(name)

    for kw_arg, kw_default in zip(target.args.kwonlyargs, target.args.kw_defaults, strict=True):
        if kw_default is None and kw_arg.arg not in kwargs:
            missing.append(kw_arg.arg)

    return missing


def run_check_file(
    file_path: str | Path,
    *,
    entrypoint: str | None = None,
    args: list[Any] | None = None,
    kwargs: dict[str, Any] | None = None,
    invariants: list[InvariantSpec] | None = None,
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
    resolved_args = list(args or [])
    resolved_kwargs = dict(kwargs or {})
    check_mode: Literal["no-llm", "fast"] = "no-llm" if no_llm else "fast"

    missing = _missing_required_args(code, resolved_entry, resolved_args, resolved_kwargs)
    if missing:
        wall_ms = int((time.monotonic() - t0) * 1000)
        return FastCheckResult(
            file=str(path),
            entrypoint=resolved_entry,
            check_mode=check_mode,
            passed=False,
            verdict="inconclusive",
            earliest_failing_date=None,
            failed_oracles=[],
            error_message=(
                f"Entrypoint `{resolved_entry}` requires argument(s) {missing}; "
                "pass --args '[...]' (and/or --kwargs '{...}') or use the web UI."
            ),
            impact=None,
            llm_calls_made=0,
            wall_time_ms=wall_ms,
        )

    report = run_no_llm_baseline(
        code,
        resolved_entry,
        args=resolved_args,
        kwargs=resolved_kwargs,
        invariants=invariants,
        sandbox_runner=sandbox_runner,
    )
    failed_oracles = sorted(
        {f.oracle for f in report.findings if not f.is_warning and not f.passed}
    )
    earliest = report.earliest_failure
    error_message: str | None = None
    earliest_date: str | None = None

    if earliest is not None:
        error_message = earliest.message
        err_type = (
            earliest.details.get("error_type") if isinstance(earliest.details, dict) else None
        )
        is_structural = err_type in _STRUCTURAL_ERROR_TYPES or any(
            marker in earliest.message for marker in _STRUCTURAL_ERROR_TYPES
        )
        earliest_date = None if is_structural else earliest.frozen_time

    impact: str | None = None
    llm_calls = 0

    if not no_llm and not report.passed and earliest is not None:
        resolved_mode = get_llm_mode(mode)
        impact = explain_failure(
            resolved_entry,
            oracle=earliest.oracle,
            frozen_time=earliest_date,
            error_message=earliest.message,
            allowed_values=[code, *resolved_args, *resolved_kwargs.values()],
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
        verdict=report.verdict,
        earliest_failing_date=earliest_date,
        failed_oracles=failed_oracles,
        error_message=error_message,
        impact=impact,
        llm_calls_made=llm_calls,
        wall_time_ms=wall_ms,
    )


def check_main(args: Any) -> int:
    """CLI handler for `python -m expiry check <file>`."""
    use_no_llm = bool(getattr(args, "no_llm", False))
    use_fast = bool(getattr(args, "fast", False)) or not use_no_llm

    parsed_args: list[Any] = []
    raw_args = getattr(args, "args", None)
    if raw_args is not None:
        try:
            loaded = json.loads(raw_args)
        except json.JSONDecodeError as exc:
            print(f"Invalid --args JSON: {exc}", file=sys.stderr)
            return 2
        if not isinstance(loaded, list):
            print("Invalid --args: expected a JSON array.", file=sys.stderr)
            return 2
        parsed_args = loaded

    parsed_kwargs: dict[str, Any] = {}
    raw_kwargs = getattr(args, "kwargs", None)
    if raw_kwargs is not None:
        try:
            loaded_kw = json.loads(raw_kwargs)
        except json.JSONDecodeError as exc:
            print(f"Invalid --kwargs JSON: {exc}", file=sys.stderr)
            return 2
        if not isinstance(loaded_kw, dict):
            print("Invalid --kwargs: expected a JSON object.", file=sys.stderr)
            return 2
        parsed_kwargs = loaded_kw

    parsed_invariants: list[InvariantSpec] = []
    raw_invs = getattr(args, "invariants", None)
    if raw_invs:
        for item in [part.strip() for part in str(raw_invs).split(",") if part.strip()]:
            if item not in INVARIANT_REGISTRY:
                known = ", ".join(sorted(INVARIANT_REGISTRY))
                print(
                    f"Unknown invariant {item!r}. Valid options: {known}",
                    file=sys.stderr,
                )
                return 2
            parsed_invariants.append(InvariantSpec(name=item))

    cache = DiskLLMCache(args.cache_dir) if getattr(args, "cache_dir", None) else None
    result = run_check_file(
        args.file,
        entrypoint=getattr(args, "entrypoint", None),
        args=parsed_args,
        kwargs=parsed_kwargs,
        invariants=parsed_invariants or None,
        no_llm=use_no_llm,
        fast=use_fast,
        mode=getattr(args, "mode", None),
        cache=cache,
    )
    if getattr(args, "json_output", False):
        print(json.dumps(result.model_dump(mode="json"), indent=2))
    else:
        status = result.verdict.upper()
        print(
            f"[{status}] {result.file}::{result.entrypoint} "
            f"(mode={result.check_mode}, llm_calls={result.llm_calls_made}, "
            f"wall={result.wall_time_ms}ms)"
        )
        if not result.passed:
            if result.earliest_failing_date:
                print(f"  Earliest failing date: {result.earliest_failing_date}")
            if result.failed_oracles:
                print(f"  Failed oracles: {', '.join(result.failed_oracles)}")
            if result.error_message:
                print(f"  Error: {result.error_message}")
            if result.impact:
                print(f"  Impact: {result.impact}")
    return 0 if result.passed else 1
