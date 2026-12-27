"""Benchmark runner, Wilson 95% intervals, and report aggregation."""

from __future__ import annotations

import datetime as dt
import json
import math
import threading
import time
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
    PriceTable,
    build_provider,
    estimate_cost_usd,
    get_llm_mode,
    load_price_table,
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


class CostLatencyStats(BaseModel):
    """Aggregated token usage, estimated cost, and sandbox vs model latency breakdown."""

    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    estimated_cost_usd: float | None = None
    llm_latency_ms: int = 0
    sandbox_latency_ms: int = 0
    wall_time_ms: int = 0
    sandbox_time_share: float = 0.0
    llm_time_share: float = 0.0
    cache_hits: int = 0
    cache_misses: int = 0


class ModelSummary(BaseModel):
    """Aggregated benchmark metrics for a single model."""

    model: str
    total_runs: int
    completed_runs: int = 0
    failed_runs: int
    generation_errors: int = 0
    incomplete_comparison: bool = False
    failure_rate: RateWithCI
    oracle_breakdown: dict[str, RateWithCI] = Field(default_factory=dict)
    warning_count: int = 0
    empty_or_blocked_count: int = 0
    median_earliest_failing_date: str | None = None
    repair_success_rate: RateWithCI = Field(
        default_factory=lambda: RateWithCI(count=0, total=0, rate=0.0, ci_95=(0.0, 0.0))
    )
    cost_latency: CostLatencyStats = Field(default_factory=CostLatencyStats)


class CommonTasksComparison(BaseModel):
    """Cross-model comparison restricted to tasks completed by every evaluated model."""

    tasks_differ: bool = False
    common_tasks: list[str] = Field(default_factory=list)
    per_model_completed_tasks: dict[str, int] = Field(default_factory=dict)
    per_model_failure_rate: dict[str, RateWithCI] = Field(default_factory=dict)


class BenchSummary(BaseModel):
    """Complete benchmark run summary across all evaluated models."""

    run_id: str
    mode: LLMMode
    suite: str = "core"
    model_ids: list[str] = Field(default_factory=list)
    tasks: list[str]
    samples: int
    incomplete_comparison: bool = False
    models: dict[str, ModelSummary]
    common_tasks_comparison: CommonTasksComparison | None = None
    per_task_cost_latency: dict[str, CostLatencyStats] = Field(default_factory=dict)
    run_cost_latency: CostLatencyStats = Field(default_factory=CostLatencyStats)
    jobs: int = 1
    max_sandboxes: int | None = None
    parallel_speedup: float | None = None


def _record_tokens(rec: EvaluationRecord) -> tuple[int, int]:
    in_tok = rec.input_tokens
    out_tok = rec.output_tokens
    if (in_tok == 0 and out_tok == 0) and isinstance(rec.usage, dict):
        in_tok = int(rec.usage.get("prompt_tokens") or rec.usage.get("input_tokens") or 0)
        out_tok = int(rec.usage.get("completion_tokens") or rec.usage.get("output_tokens") or 0)
    return in_tok, out_tok


def _build_cost_latency(
    records: list[EvaluationRecord],
    *,
    price_table: PriceTable,
    override_wall_ms: int | None = None,
) -> CostLatencyStats:
    in_tok_total = 0
    out_tok_total = 0
    llm_ms = 0
    sandbox_ms = 0
    wall_ms = 0
    cache_hits = 0
    cache_misses = 0
    cost_parts: list[float] = []
    any_missing_cost = False

    for rec in records:
        in_tok, out_tok = _record_tokens(rec)
        in_tok_total += in_tok
        out_tok_total += out_tok
        llm_ms += rec.llm_latency_ms
        sandbox_ms += rec.sandbox_latency_ms
        wall_ms += rec.wall_time_ms
        if rec.cached:
            cache_hits += 1
        else:
            cache_misses += 1
        est = estimate_cost_usd(rec.model, in_tok, out_tok, price_table=price_table)
        if est is None:
            any_missing_cost = True
        else:
            cost_parts.append(est)

    active_ms = llm_ms + sandbox_ms
    sb_share = round(sandbox_ms / active_ms, 4) if active_ms > 0 else 0.0
    llm_share = round(llm_ms / active_ms, 4) if active_ms > 0 else 0.0
    est_cost = round(sum(cost_parts), 6) if (cost_parts and not any_missing_cost) else None
    return CostLatencyStats(
        input_tokens=in_tok_total,
        output_tokens=out_tok_total,
        total_tokens=in_tok_total + out_tok_total,
        estimated_cost_usd=est_cost,
        llm_latency_ms=llm_ms,
        sandbox_latency_ms=sandbox_ms,
        wall_time_ms=override_wall_ms if override_wall_ms is not None else wall_ms,
        sandbox_time_share=sb_share,
        llm_time_share=llm_share,
        cache_hits=cache_hits,
        cache_misses=cache_misses,
    )


def aggregate_records(
    records: list[EvaluationRecord],
    *,
    run_id: str,
    mode: LLMMode,
    task_ids: list[str],
    samples: int,
    suite: str = "core",
    price_table: PriceTable | None = None,
    run_wall_time_ms: int | None = None,
    jobs: int = 1,
    max_sandboxes: int | None = None,
) -> BenchSummary:
    """Aggregate raw `EvaluationRecord` items into per-model summaries."""
    table = price_table if price_table is not None else load_price_table()
    by_model: dict[str, list[EvaluationRecord]] = {}
    by_task: dict[str, list[EvaluationRecord]] = {}
    for rec in records:
        by_model.setdefault(rec.model, []).append(rec)
        by_task.setdefault(rec.task_id, []).append(rec)

    summaries: dict[str, ModelSummary] = {}
    for model_name, model_records in by_model.items():
        total = len(model_records)
        completed = 0
        failed = 0
        generation_errors = 0

        oracle_counts: Counter[str] = Counter()
        warning_count = 0
        failing_dates: list[str] = []
        repair_attempted = 0
        repair_succeeded = 0

        for rec in model_records:
            status = rec.resolved_status()
            if status == "generation_error":
                generation_errors += 1
                continue

            completed += 1
            warning_count += len(rec.report.warnings)
            if status == "fail":
                failed += 1
                for oracle in rec.failed_oracles:
                    oracle_counts[oracle] += 1
                if rec.earliest_failing_date:
                    failing_dates.append(rec.earliest_failing_date)
            if rec.repair_attempted:
                repair_attempted += 1
                if rec.repair_succeeded:
                    repair_succeeded += 1

        failure_ci = wilson_interval(failed, completed)
        incomplete = total > 0 and (generation_errors / total) > 0.10

        breakdown: dict[str, RateWithCI] = {}
        for oracle_name in ("A", "B", "C", "D"):
            cnt = oracle_counts.get(oracle_name, 0)
            breakdown[oracle_name] = RateWithCI(
                count=cnt,
                total=completed,
                rate=round(cnt / completed, 4) if completed else 0.0,
                ci_95=wilson_interval(cnt, completed),
            )

        summaries[model_name] = ModelSummary(
            model=model_name,
            total_runs=total,
            completed_runs=completed,
            failed_runs=failed,
            generation_errors=generation_errors,
            incomplete_comparison=incomplete,
            failure_rate=RateWithCI(
                count=failed,
                total=completed,
                rate=round(failed / completed, 4) if completed else 0.0,
                ci_95=failure_ci,
            ),
            oracle_breakdown=breakdown,
            warning_count=warning_count,
            empty_or_blocked_count=generation_errors,
            median_earliest_failing_date=median_iso_date(failing_dates),
            repair_success_rate=RateWithCI(
                count=repair_succeeded,
                total=repair_attempted,
                rate=round(repair_succeeded / repair_attempted, 4) if repair_attempted else 0.0,
                ci_95=wilson_interval(repair_succeeded, repair_attempted),
            ),
            cost_latency=_build_cost_latency(model_records, price_table=table),
        )

    per_task_stats = {
        tid: _build_cost_latency(by_task.get(tid, []), price_table=table) for tid in task_ids
    }
    run_stats = _build_cost_latency(
        records,
        price_table=table,
        override_wall_ms=run_wall_time_ms,
    )
    serial_work_ms = sum(r.wall_time_ms for r in records)
    speedup: float | None = None
    if jobs > 1 and run_stats.wall_time_ms > 0 and serial_work_ms > 0:
        speedup = round(serial_work_ms / run_stats.wall_time_ms, 2)

    common_comparison: CommonTasksComparison | None = None
    if len(by_model) >= 2:
        completed_task_sets: dict[str, set[str]] = {
            m: {r.task_id for r in recs if r.resolved_status() != "generation_error"}
            for m, recs in by_model.items()
        }
        common_set = (
            set.intersection(*completed_task_sets.values()) if completed_task_sets else set()
        )
        ordered_common = [t for t in task_ids if t in common_set]
        for t in sorted(common_set):
            if t not in ordered_common:
                ordered_common.append(t)
        tasks_differ = len({frozenset(s) for s in completed_task_sets.values()}) > 1

        per_model_common_rates: dict[str, RateWithCI] = {}
        for m, recs in by_model.items():
            sub_recs = [
                r
                for r in recs
                if r.task_id in common_set and r.resolved_status() != "generation_error"
            ]
            sub_total = len(sub_recs)
            sub_failed = sum(1 for r in sub_recs if r.resolved_status() == "fail")
            per_model_common_rates[m] = RateWithCI(
                count=sub_failed,
                total=sub_total,
                rate=round(sub_failed / sub_total, 4) if sub_total else 0.0,
                ci_95=wilson_interval(sub_failed, sub_total),
            )
        common_comparison = CommonTasksComparison(
            tasks_differ=tasks_differ,
            common_tasks=ordered_common,
            per_model_completed_tasks={m: len(s) for m, s in completed_task_sets.items()},
            per_model_failure_rate=per_model_common_rates,
        )

    any_incomplete = any(ms.incomplete_comparison for ms in summaries.values())
    return BenchSummary(
        run_id=run_id,
        mode=mode,
        suite=suite,
        model_ids=list(summaries.keys()),
        tasks=task_ids,
        samples=samples,
        incomplete_comparison=any_incomplete,
        models=summaries,
        common_tasks_comparison=common_comparison,
        per_task_cost_latency=per_task_stats,
        run_cost_latency=run_stats,
        jobs=jobs,
        max_sandboxes=max_sandboxes,
        parallel_speedup=speedup,
    )


def render_summary_markdown(summary: BenchSummary) -> str:
    """Render a human-readable Markdown report from `BenchSummary`."""
    model_list = ", ".join(f"`{m}`" for m in (summary.model_ids or list(summary.models.keys())))
    lines = [
        f"# Expiry Date Benchmark Summary (`{summary.run_id}`)",
        "",
        f"- **Mode:** `{summary.mode}`",
        f"- **Suite:** `{summary.suite}`",
        f"- **Models:** {model_list}",
        f"- **Tasks ({len(summary.tasks)}):** {', '.join(summary.tasks)}",
        f"- **Samples per task:** {summary.samples}",
        "",
    ]
    if summary.incomplete_comparison:
        incomplete_models = [m for m, ms in summary.models.items() if ms.incomplete_comparison]
        lines.extend(
            [
                "> **WARNING — INCOMPLETE COMPARISON:** More than 10% of generations failed to "
                f"complete for {', '.join(f'`{m}`' for m in incomplete_models)} (e.g., HTTP "
                "errors or empty/blocked responses). Failure rates below are computed over "
                "**completed** generations only; generation errors are listed separately and "
                "never counted as code failures.",
                "",
            ]
        )
    lines.extend(
        [
            "| Model | Completed / Total | Failure Rate (95% Wilson CI) | Generation Errors | "
            "Oracle A | Oracle B | Oracle C | Oracle D | Warnings (E) | "
            "Median Earliest Failing Date | Repair Success (95% Wilson CI) |",
            "| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |",
        ]
    )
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
        gen_err_rate = (ms.generation_errors / ms.total_runs) if ms.total_runs else 0.0
        gen_err_cell = (
            f"{ms.generation_errors} ({gen_err_rate:.1%}) INCOMPLETE"
            if ms.incomplete_comparison
            else f"{ms.generation_errors} ({gen_err_rate:.1%})"
        )
        fail_cell = (
            f"{fr.count}/{fr.total} {fr.rate:.1%} ({ci_lo:.1%}–{ci_hi:.1%})"
            if fr.total > 0
            else "—"
        )
        lines.append(
            f"| `{model_name}` | {ms.completed_runs}/{ms.total_runs} | "
            f"{fail_cell} | {gen_err_cell} | "
            f"{oa.count} ({oa.rate:.1%}) | {ob.count} ({ob.rate:.1%}) | "
            f"{oc.count} ({oc.rate:.1%}) | {od.count} ({od.rate:.1%}) | "
            f"{ms.warning_count} | `{med}` | {repair_cell} |"
        )

    cc = summary.common_tasks_comparison
    if cc is not None and cc.tasks_differ:
        n_common = len(cc.common_tasks)
        common_list = ", ".join(cc.common_tasks) if cc.common_tasks else "none"
        lines.extend(
            [
                "",
                "## Common-Tasks Comparison",
                "",
                f"> **Note:** Models were not evaluated on the same tasks. Cross-model "
                f"comparisons are only valid on the common subset of **{n_common}** "
                "task(s) completed by all models.",
                "",
                f"- **Common tasks ({n_common}):** {common_list}",
                "",
                "| Model | Completed on Common Subset | "
                "Failure Rate on Common Subset (95% Wilson CI) |",
                "| --- | ---: | --- |",
            ]
        )
        for model_name, rate_ci in cc.per_model_failure_rate.items():
            c_lo, c_hi = rate_ci.ci_95
            cell = (
                f"{rate_ci.count}/{rate_ci.total} {rate_ci.rate:.1%} ({c_lo:.1%}–{c_hi:.1%})"
                if rate_ci.total > 0
                else "—"
            )
            lines.append(f"| `{model_name}` | {rate_ci.total}/{n_common} | {cell} |")

    def _fmt_cost(val: float | None) -> str:
        return f"${val:.6f}" if val is not None else "unconfigured (`prices.yaml`)"

    def _fmt_sec(ms: int) -> str:
        return f"{ms / 1000.0:.2f}s"

    rc = summary.run_cost_latency
    lines.extend(
        [
            "",
            "## Cost & Latency",
            "",
            f"- **Full run tokens:** {rc.input_tokens:,} input / {rc.output_tokens:,} output "
            f"({rc.total_tokens:,} total)",
            f"- **Estimated full run cost:** {_fmt_cost(rc.estimated_cost_usd)}",
            f"- **Full run wall-clock time:** {_fmt_sec(rc.wall_time_ms)}",
            f"- **Time share (sandbox vs model wait):** "
            f"{rc.sandbox_time_share:.1%} sandbox ({_fmt_sec(rc.sandbox_latency_ms)}) vs "
            f"{rc.llm_time_share:.1%} model ({_fmt_sec(rc.llm_latency_ms)})",
            f"- **Cache hits / misses:** {rc.cache_hits} hits / {rc.cache_misses} misses",
            f"- **Concurrency:** `--jobs {summary.jobs}`"
            + (
                f" (max {summary.max_sandboxes} parallel sandboxes)"
                if summary.max_sandboxes is not None
                else ""
            )
            + (
                f", observed speed-up `{summary.parallel_speedup:.2f}x` "
                "(sum of per-sample wall time / run wall-clock; bounded by API rate limits and "
                "sandbox cap)"
                if summary.parallel_speedup is not None
                else " (serial run)"
            ),
            "",
            "### Per Model",
            "",
            "| Model | Input Tokens | Output Tokens | Est. Cost (USD) | Wall Time | "
            "Sandbox Share | Model Share | Cache Hits/Misses |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for model_name, ms in summary.models.items():
        cl = ms.cost_latency
        lines.append(
            f"| `{model_name}` | {cl.input_tokens:,} | {cl.output_tokens:,} | "
            f"{_fmt_cost(cl.estimated_cost_usd)} | {_fmt_sec(cl.wall_time_ms)} | "
            f"{cl.sandbox_time_share:.1%} | {cl.llm_time_share:.1%} | "
            f"{cl.cache_hits}/{cl.cache_misses} |"
        )

    if summary.per_task_cost_latency:
        lines.extend(
            [
                "",
                "### Per Task",
                "",
                "| Task | Input Tokens | Output Tokens | Est. Cost (USD) | Wall Time | "
                "Sandbox Share | Model Share |",
                "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
            ]
        )
        for task_id, cl in summary.per_task_cost_latency.items():
            lines.append(
                f"| `{task_id}` | {cl.input_tokens:,} | {cl.output_tokens:,} | "
                f"{_fmt_cost(cl.estimated_cost_usd)} | {_fmt_sec(cl.wall_time_ms)} | "
                f"{cl.sandbox_time_share:.1%} | {cl.llm_time_share:.1%} |"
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
    fast: bool = False,
    jobs: int = DEFAULT_BENCH_JOBS,
    max_sandboxes: int | None = None,
    suite: str = "core",
) -> tuple[Path, BenchSummary]:
    """Run benchmark across `models` x `tasks` x `samples` and write artifacts.

    When `fast=True`, runs the baseline plus strictly one LLM call per sample
    (disabling multi-call repair passes).
    """
    if fast:
        repair = False
    resolved_mode = get_llm_mode(mode)
    run_id = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ")
    target_dir = Path(out_dir) if out_dir is not None else DEFAULT_RESULTS_DIR / run_id
    target_dir.mkdir(parents=True, exist_ok=True)

    cache = DiskLLMCache(cache_dir=cache_dir)
    if sandbox_runner is not None:
        sandbox = sandbox_runner
    elif max_sandboxes is not None:
        sandbox = DockerSandboxRunner(max_concurrent_sandboxes=max_sandboxes)
    else:
        sandbox = DockerSandboxRunner()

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
                status="generation_error",
                passed=False,
                failed_oracles=[],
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

    t_run_start = time.monotonic()
    max_workers = max(1, jobs)
    if max_workers == 1 or len(work_items) <= 1:
        records = [_run_one(item) for item in work_items]
    else:
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            records = list(pool.map(_run_one, work_items))
    run_wall_ms = int((time.monotonic() - t_run_start) * 1000)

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
        suite=suite,
        run_wall_time_ms=run_wall_ms,
        jobs=max_workers,
        max_sandboxes=sandbox.max_concurrent_sandboxes,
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
    tasks_dir_name = Path(args.tasks_dir).name.lower()
    suite = "extended" if "extended" in tasks_dir_name else "core"
    out_dir, summary = run_benchmark(
        models=models,
        samples=samples,
        tasks=tasks,
        mode=args.mode,
        out_dir=args.out_dir,
        cache_dir=args.cache_dir,
        repair=getattr(args, "repair", False),
        fast=getattr(args, "fast", False),
        jobs=getattr(args, "jobs", DEFAULT_BENCH_JOBS),
        max_sandboxes=getattr(args, "max_sandboxes", None),
        suite=suite,
    )
    print(f"Benchmark complete: {out_dir}")
    for model_name, ms in summary.models.items():
        fr = ms.failure_rate
        print(
            f"  {model_name}: completed {ms.completed_runs}/{ms.total_runs}, "
            f"failed {ms.failed_runs}/{ms.completed_runs} "
            f"({fr.rate:.1%}, 95% CI {fr.ci_95[0]:.1%}..{fr.ci_95[1]:.1%}), "
            f"gen_errors={ms.generation_errors}"
        )
    return 0
