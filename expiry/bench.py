"""Benchmark runner, Wilson 95% intervals, and report aggregation."""

from __future__ import annotations

import datetime as dt
import json
import math
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import httpx
from pydantic import BaseModel, Field

from expiry.fixer import propose_fix
from expiry.llm import (
    DEFAULT_BENCH_JOBS,
    DiskLLMCache,
    LLMMode,
    build_provider,
    get_llm_mode,
)
from expiry.oracles import OracleFinding, OracleReport
from expiry.runner import EvaluationRecord, evaluate_task_with_llm
from expiry.sandbox import DockerSandboxRunner
from expiry.tasks import DEFAULT_TASKS_DIR, TaskSpec, get_task, load_tasks_dir

DEFAULT_RESULTS_DIR = Path("results") / "runs"
Z_95 = 1.959963984540054


def wilson_interval(count: int, total: int, z: float = Z_95) -> tuple[float, float]:
    """Compute the Wilson score confidence interval for proportion `count / total`."""
    if total <= 0:
        return (0.0, 0.0)
    p = count / total
    z2 = z * z
    denom = 1.0 + z2 / total
    center = (p + z2 / (2.0 * total)) / denom
    half_width = (z / denom) * math.sqrt((p * (1.0 - p) + z2 / (4.0 * total)) / total)
    return (max(0.0, round(center - half_width, 4)), min(1.0, round(center + half_width, 4)))


def median_iso_date(timestamps: list[str]) -> str | None:
    """Return the median ISO-8601 timestamp string from a non-empty list, or None."""
    if not timestamps:
        return None
    ordered = sorted(timestamps)
    mid = len(ordered) // 2
    return ordered[mid]


class RateWithCI(BaseModel):
    """Proportion and Wilson 95% confidence interval."""

    count: int
    total: int
    rate: float
    ci_95: tuple[float, float]


class ModelSummary(BaseModel):
    """Aggregated benchmark metrics for a single model."""

    model: str
    total_runs: int
    failed_runs: int
    failure_rate: RateWithCI
    oracle_breakdown: dict[str, RateWithCI] = Field(default_factory=dict)
    warning_count: int = 0
    empty_or_blocked_count: int = 0
    median_earliest_failing_date: str | None = None
    repair_success_rate: RateWithCI = Field(
        default_factory=lambda: RateWithCI(count=0, total=0, rate=0.0, ci_95=(0.0, 0.0))
    )


class BenchSummary(BaseModel):
    """Complete benchmark run summary across all evaluated models."""

    run_id: str
    mode: LLMMode
    model_ids: list[str] = Field(default_factory=list)
    tasks: list[str]
    samples: int
    models: dict[str, ModelSummary]


def aggregate_records(
    records: list[EvaluationRecord],
    *,
    run_id: str,
    mode: LLMMode,
    task_ids: list[str],
    samples: int,
) -> BenchSummary:
    """Aggregate raw `EvaluationRecord` items into per-model summaries."""
    by_model: dict[str, list[EvaluationRecord]] = {}
    for rec in records:
        by_model.setdefault(rec.model, []).append(rec)

    summaries: dict[str, ModelSummary] = {}
    for model_name, model_records in by_model.items():
        total = len(model_records)
        failed = sum(1 for r in model_records if not r.passed)
        failure_ci = wilson_interval(failed, total)

        oracle_counts: Counter[str] = Counter()
        warning_count = 0
        empty_or_blocked_count = 0
        failing_dates: list[str] = []
        repair_attempted = 0
        repair_succeeded = 0

        for rec in model_records:
            for oracle in rec.failed_oracles:
                oracle_counts[oracle] += 1
            warning_count += len(rec.report.warnings)
            if rec.generation_error or not rec.code.strip():
                empty_or_blocked_count += 1
            if not rec.passed and rec.earliest_failing_date:
                failing_dates.append(rec.earliest_failing_date)
            if rec.repair_attempted:
                repair_attempted += 1
                if rec.repair_succeeded:
                    repair_succeeded += 1

        breakdown: dict[str, RateWithCI] = {}
        for oracle_name in ("A", "B", "C", "D"):
            cnt = oracle_counts.get(oracle_name, 0)
            breakdown[oracle_name] = RateWithCI(
                count=cnt,
                total=total,
                rate=round(cnt / total, 4) if total else 0.0,
                ci_95=wilson_interval(cnt, total),
            )

        summaries[model_name] = ModelSummary(
            model=model_name,
            total_runs=total,
            failed_runs=failed,
            failure_rate=RateWithCI(
                count=failed,
                total=total,
                rate=round(failed / total, 4) if total else 0.0,
                ci_95=failure_ci,
            ),
            oracle_breakdown=breakdown,
            warning_count=warning_count,
            empty_or_blocked_count=empty_or_blocked_count,
            median_earliest_failing_date=median_iso_date(failing_dates),
            repair_success_rate=RateWithCI(
                count=repair_succeeded,
                total=repair_attempted,
                rate=round(repair_succeeded / repair_attempted, 4) if repair_attempted else 0.0,
                ci_95=wilson_interval(repair_succeeded, repair_attempted),
            ),
        )

    return BenchSummary(
        run_id=run_id,
        mode=mode,
        model_ids=list(summaries.keys()),
        tasks=task_ids,
        samples=samples,
        models=summaries,
    )


def render_summary_markdown(summary: BenchSummary) -> str:
    """Render a human-readable Markdown report from `BenchSummary`."""
    model_list = ", ".join(f"`{m}`" for m in (summary.model_ids or list(summary.models.keys())))
    lines = [
        f"# Expiry Date Benchmark Summary (`{summary.run_id}`)",
        "",
        f"- **Mode:** `{summary.mode}`",
        f"- **Models:** {model_list}",
        f"- **Tasks ({len(summary.tasks)}):** {', '.join(summary.tasks)}",
        f"- **Samples per task:** {summary.samples}",
        "",
        "| Model | Failed / Total | Failure Rate (95% Wilson CI) | "
        "Oracle A | Oracle B | Oracle C | Oracle D | Warnings (E) | Empty/Blocked | "
        "Median Earliest Failing Date | Repair Success (95% Wilson CI) |",
        "| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |",
    ]
    for model_name, ms in summary.models.items():
        fr = ms.failure_rate
        ci_lo, ci_hi = fr.ci_95
        oa = ms.oracle_breakdown["A"]
        ob = ms.oracle_breakdown["B"]
        oc = ms.oracle_breakdown["C"]
        od = ms.oracle_breakdown["D"]
        med = ms.median_earliest_failing_date or "—"
        rs = ms.repair_success_rate
        if rs.total > 0:
            r_lo, r_hi = rs.ci_95
            repair_cell = f"{rs.count}/{rs.total} {rs.rate:.1%} ({r_lo:.1%}–{r_hi:.1%})"
        else:
            repair_cell = "—"
        lines.append(
            f"| `{model_name}` | {ms.failed_runs}/{ms.total_runs} | "
            f"{fr.rate:.1%} ({ci_lo:.1%}–{ci_hi:.1%}) | "
            f"{oa.count} ({oa.rate:.1%}) | {ob.count} ({ob.rate:.1%}) | "
            f"{oc.count} ({oc.rate:.1%}) | {od.count} ({od.rate:.1%}) | "
            f"{ms.warning_count} | {ms.empty_or_blocked_count} | `{med}` | {repair_cell} |"
        )
    lines.extend(
        [
            "",
            "> **Note:** Python only. A clean result means no failure was found under the "
            "tested dates, time zones, and oracles — not a guarantee of correctness or safety.",
            "",
        ]
    )
    return "\n".join(lines)


def resolve_tasks(
    task_arg: str,
    *,
    smoke: bool = False,
    tasks_dir: str | Path = DEFAULT_TASKS_DIR,
) -> list[TaskSpec]:
    """Resolve `--tasks` (`all` or comma-separated IDs) and apply `--smoke` (2 tasks)."""
    if task_arg.strip().lower() == "all":
        tasks = load_tasks_dir(tasks_dir)
    else:
        ids = [part.strip() for part in task_arg.split(",") if part.strip()]
        tasks = [get_task(tid, tasks_dir) for tid in ids]
    if smoke:
        return tasks[:2]
    return tasks


def parse_models_arg(models_arg: str) -> list[str]:
    """Parse a comma-separated `--models` argument into a non-empty list."""
    models = [m.strip() for m in models_arg.split(",") if m.strip()]
    if not models:
        raise ValueError("At least one model must be specified via --models")
    return models


def run_benchmark(
    *,
    models: list[str],
    samples: int = 1,
    tasks: list[TaskSpec],
    mode: LLMMode | None = None,
    out_dir: str | Path | None = None,
    cache_dir: str | Path | None = None,
    sandbox_runner: DockerSandboxRunner | None = None,
    repair: bool = False,
    jobs: int = DEFAULT_BENCH_JOBS,
) -> tuple[Path, BenchSummary]:
    """Run benchmark across `models` x `tasks` x `samples` and write artifacts."""
    resolved_mode = get_llm_mode(mode)
    run_id = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ")
    target_dir = Path(out_dir) if out_dir is not None else DEFAULT_RESULTS_DIR / run_id
    target_dir.mkdir(parents=True, exist_ok=True)

    cache = DiskLLMCache(cache_dir=cache_dir)
    sandbox = sandbox_runner or DockerSandboxRunner()

    providers = [build_provider(model_spec) for model_spec in models]
    work_items = [
        (provider, task, sample_idx)
        for provider in providers
        for task in tasks
        for sample_idx in range(samples)
    ]

    total_items = len(work_items)
    lock = threading.Lock()
    completed = 0
    consecutive_errors = 0

    def _run_one(item: tuple[Any, TaskSpec, int]) -> EvaluationRecord:
        nonlocal completed, consecutive_errors
        provider, task, sample_idx = item
        with lock:
            if consecutive_errors > 10:
                raise RuntimeError("Aborted benchmark: more than 10 consecutive provider errors.")
        try:
            rec = evaluate_task_with_llm(
                task,
                provider,
                sample_index=sample_idx,
                mode=resolved_mode,
                cache=cache,
                sandbox_runner=sandbox,
            )
            if repair and not rec.passed and rec.code.strip():
                fix_prop = propose_fix(
                    task,
                    rec.code,
                    rec.report,
                    provider=provider,
                    mode=resolved_mode,
                    cache=cache,
                    sandbox_runner=sandbox,
                )
                rec = rec.model_copy(
                    update={
                        "repair_attempted": True,
                        "repair_succeeded": fix_prop.repair_succeeded,
                    }
                )
            with lock:
                consecutive_errors = 0
                completed += 1
                status_str = "PASS" if rec.passed else f"FAIL({','.join(rec.failed_oracles)})"
                print(
                    f"[{completed}/{total_items}] {provider.model} {task.id} "
                    f"s{sample_idx} -> {status_str} (cached={rec.cached})",
                    flush=True,
                )
            return rec
        except httpx.HTTPError as exc:
            with lock:
                consecutive_errors += 1
                err_count = consecutive_errors
                completed += 1
                print(
                    f"[{completed}/{total_items}] {provider.model} {task.id} "
                    f"s{sample_idx} -> HTTP_ERROR({type(exc).__name__}) "
                    f"[consecutive={err_count}]",
                    flush=True,
                )
                if err_count > 10:
                    raise RuntimeError(
                        f"Aborted benchmark after {err_count} consecutive HTTP errors: {exc}"
                    ) from exc
            reason = f"Provider HTTP error: {type(exc).__name__}"
            finding = OracleFinding(
                oracle="A",
                passed=False,
                case_name="generation",
                message=reason,
            )
            return EvaluationRecord(
                task_id=task.id,
                model=provider.model,
                provider=provider.provider_name,
                sample_index=sample_idx,
                cache_key="",
                cached=False,
                mode=resolved_mode,
                code="",
                passed=False,
                failed_oracles=["A"],
                earliest_failing_date=None,
                generation_error=reason,
                report=OracleReport(
                    task_id=task.id,
                    passed=False,
                    findings=[finding],
                    warnings=[],
                    earliest_failure=finding,
                ),
            )

    max_workers = max(1, jobs)
    if max_workers == 1 or len(work_items) <= 1:
        records = [_run_one(item) for item in work_items]
    else:
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            records = list(pool.map(_run_one, work_items))

    raw_path = target_dir / "raw.jsonl"
    with raw_path.open("w", encoding="utf-8") as raw_file:
        for rec in records:
            raw_file.write(json.dumps(rec.model_dump(mode="json")) + "\n")

    summary = aggregate_records(
        records,
        run_id=run_id,
        mode=resolved_mode,
        task_ids=[t.id for t in tasks],
        samples=samples,
    )
    (target_dir / "summary.json").write_text(
        json.dumps(summary.model_dump(mode="json"), indent=2),
        encoding="utf-8",
    )
    (target_dir / "summary.md").write_text(
        render_summary_markdown(summary),
        encoding="utf-8",
    )
    return target_dir, summary


def summarize_existing_run(run_dir: str | Path) -> tuple[Path, BenchSummary]:
    """Re-aggregate an existing `raw.jsonl` run directory offline."""
    target_dir = Path(run_dir)
    raw_path = target_dir / "raw.jsonl"
    if not raw_path.is_file():
        raise FileNotFoundError(f"raw.jsonl not found in {target_dir}")

    records = [
        EvaluationRecord.model_validate_json(line)
        for line in raw_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    task_ids = list(dict.fromkeys(r.task_id for r in records))
    max_sample = max((r.sample_index for r in records), default=0) + 1
    mode: LLMMode = records[0].mode if records else "replay"
    summary = aggregate_records(
        records,
        run_id=target_dir.name,
        mode=mode,
        task_ids=task_ids,
        samples=max_sample if records else 0,
    )
    (target_dir / "summary.json").write_text(
        json.dumps(summary.model_dump(mode="json"), indent=2),
        encoding="utf-8",
    )
    (target_dir / "summary.md").write_text(
        render_summary_markdown(summary),
        encoding="utf-8",
    )
    return target_dir, summary


def bench_main(args: Any) -> int:
    """CLI handler for `python -m expiry bench`."""
    tasks = resolve_tasks(args.tasks, smoke=args.smoke, tasks_dir=args.tasks_dir)
    samples = 1 if args.smoke else args.samples
    models = parse_models_arg(args.models)
    out_dir, summary = run_benchmark(
        models=models,
        samples=samples,
        tasks=tasks,
        mode=args.mode,
        out_dir=args.out_dir,
        cache_dir=args.cache_dir,
        repair=getattr(args, "repair", False),
        jobs=getattr(args, "jobs", DEFAULT_BENCH_JOBS),
    )
    print(f"Benchmark complete: {out_dir}")
    for model_name, ms in summary.models.items():
        fr = ms.failure_rate
        print(
            f"  {model_name}: {ms.failed_runs}/{ms.total_runs} failed "
            f"({fr.rate:.1%}, 95% CI {fr.ci_95[0]:.1%}..{fr.ci_95[1]:.1%})"
        )
    return 0
