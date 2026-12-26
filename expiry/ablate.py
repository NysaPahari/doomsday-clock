"""Three-way ablation experiment: (a) no-LLM baseline, (b) +LLM rules, (c) full + repair."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from expiry.analyzer import propose_analysis
from expiry.baseline import FIXED_RISKY_DATES, run_no_llm_baseline
from expiry.bench import DEFAULT_RESULTS_DIR, RateWithCI, wilson_interval
from expiry.fixer import propose_fix
from expiry.llm import DiskLLMCache, LLMMode, build_provider, get_llm_mode
from expiry.oracles import run_oracles
from expiry.runner import EvaluationRecord
from expiry.sandbox import DockerSandboxRunner
from expiry.tasks import DEFAULT_TASKS_DIR, TaskSpec, load_tasks_dir

DEFAULT_ABLATION_DIR = Path("results") / "ablation"


class AblationConfigSummary(BaseModel):
    """Metrics with Wilson 95% intervals for one ablation configuration."""

    name: str
    total_samples: int
    failures_found: RateWithCI
    false_alarms: RateWithCI
    llm_only_failures: RateWithCI | None = None
    repair_success: RateWithCI | None = None


class AblationSummary(BaseModel):
    """Complete three-way ablation comparison report."""

    source_run: str
    mode: LLMMode
    total_samples: int
    configs: dict[str, AblationConfigSummary]


def _rate_ci(count: int, total: int) -> RateWithCI:
    return RateWithCI(
        count=count,
        total=total,
        rate=round(count / total, 4) if total else 0.0,
        ci_95=wilson_interval(count, total),
    )


def find_latest_raw_jsonl(results_dir: str | Path = DEFAULT_RESULTS_DIR) -> Path:
    """Locate the newest `results/runs/<ts>/raw.jsonl` file."""
    base = Path(results_dir)
    if not base.is_dir():
        raise FileNotFoundError(f"Results directory not found: {base}")
    for run_dir in sorted(base.iterdir(), reverse=True):
        candidate = run_dir / "raw.jsonl"
        if run_dir.is_dir() and candidate.is_file():
            return candidate
    raise FileNotFoundError(f"No raw.jsonl found under {base}")


def render_ablation_markdown(summary: AblationSummary) -> str:
    """Render the three-way ablation table with Wilson 95% confidence intervals."""
    lines = [
        "# Expiry Date Ablation Summary",
        "",
        f"- **Source run:** `{summary.source_run}`",
        f"- **Mode:** `{summary.mode}`",
        f"- **Evaluated code samples:** {summary.total_samples}",
        "",
        "| Configuration | Failures Found (95% Wilson CI) | LLM-Only Failures (95% Wilson CI) | "
        "False Alarms (95% Wilson CI) | Repair Success (95% Wilson CI) |",
        "| --- | --- | --- | --- | --- |",
    ]
    for cfg in summary.configs.values():
        ff = cfg.failures_found
        fa = cfg.false_alarms
        ff_str = f"{ff.count}/{ff.total} {ff.rate:.1%} ({ff.ci_95[0]:.1%}–{ff.ci_95[1]:.1%})"
        fa_str = f"{fa.count}/{fa.total} {fa.rate:.1%} ({fa.ci_95[0]:.1%}–{fa.ci_95[1]:.1%})"
        if cfg.llm_only_failures is not None:
            lo = cfg.llm_only_failures
            lo_str = f"{lo.count}/{lo.total} {lo.rate:.1%} ({lo.ci_95[0]:.1%}–{lo.ci_95[1]:.1%})"
        else:
            lo_str = "—"
        if cfg.repair_success is not None and cfg.repair_success.total > 0:
            rs = cfg.repair_success
            rs_str = f"{rs.count}/{rs.total} {rs.rate:.1%} ({rs.ci_95[0]:.1%}–{rs.ci_95[1]:.1%})"
        else:
            rs_str = "—"
        lines.append(f"| {cfg.name} | {ff_str} | {lo_str} | {fa_str} | {rs_str} |")

    lines.extend(
        [
            "",
            "> **False alarm definition:** A reported failure that the hand-written reference "
            "solution also exhibits under the same configuration.",
            "",
        ]
    )
    return "\n".join(lines)


def run_ablation(
    *,
    raw_jsonl_path: str | Path | None = None,
    mode: LLMMode | None = None,
    out_dir: str | Path | None = None,
    cache_dir: str | Path | None = None,
    tasks_dir: str | Path = DEFAULT_TASKS_DIR,
    sandbox_runner: DockerSandboxRunner | None = None,
    max_samples: int | None = None,
) -> tuple[Path, AblationSummary]:
    """Compare (a) no-LLM baseline, (b) +LLM rules/dates, and (c) full + repair."""
    resolved_mode = get_llm_mode(mode)
    raw_path = Path(raw_jsonl_path) if raw_jsonl_path is not None else find_latest_raw_jsonl()
    target_dir = Path(out_dir) if out_dir is not None else DEFAULT_ABLATION_DIR
    target_dir.mkdir(parents=True, exist_ok=True)

    tasks_by_id: dict[str, TaskSpec] = {t.id: t for t in load_tasks_dir(tasks_dir)}
    all_records = [
        EvaluationRecord.model_validate_json(line)
        for line in raw_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    samples = [
        r
        for r in all_records
        if r.resolved_status() != "generation_error" and r.code.strip() and r.task_id in tasks_by_id
    ]
    if max_samples is not None:
        samples = samples[:max_samples]

    cache = DiskLLMCache(cache_dir=cache_dir)
    sandbox = sandbox_runner or DockerSandboxRunner()

    a_fail = a_false = 0
    b_fail = b_false = b_only = 0
    c_fail = c_false = c_repair_attempted = c_repair_succeeded = 0

    for rec in samples:
        task = tasks_by_id[rec.task_id]
        base_args = task.cases[0].args
        base_kwargs = task.cases[0].kwargs

        # (a) Deterministic baseline, no LLM
        rep_a = run_no_llm_baseline(
            rec.code,
            task.entrypoint,
            args=base_args,
            kwargs=base_kwargs,
            tz_invariant=task.tz_invariant,
            invariants=[],
            sandbox_runner=sandbox,
        )
        ref_a = run_no_llm_baseline(
            task.reference_solution,
            task.entrypoint,
            args=base_args,
            kwargs=base_kwargs,
            tz_invariant=task.tz_invariant,
            invariants=[],
            sandbox_runner=sandbox,
        )
        a_failed = not rep_a.passed
        if a_failed:
            a_fail += 1
            if not ref_a.passed:
                a_false += 1

        # (b) Baseline + LLM-proposed task-specific rules and dates
        proposal = propose_analysis(
            rec.code,
            entrypoint=task.entrypoint,
            mode=resolved_mode,
            cache=cache,
        )
        merged_dates = tuple(dict.fromkeys([*FIXED_RISKY_DATES, *proposal.risky_dates]))
        rep_b = run_no_llm_baseline(
            rec.code,
            task.entrypoint,
            args=base_args,
            kwargs=base_kwargs,
            dates=merged_dates,
            tz_invariant=proposal.tz_invariant,
            invariants=proposal.invariants,
            sandbox_runner=sandbox,
        )
        ref_b = run_no_llm_baseline(
            task.reference_solution,
            task.entrypoint,
            args=base_args,
            kwargs=base_kwargs,
            dates=merged_dates,
            tz_invariant=proposal.tz_invariant,
            invariants=proposal.invariants,
            sandbox_runner=sandbox,
        )
        b_failed = not rep_b.passed
        if b_failed:
            b_fail += 1
            if not ref_b.passed:
                b_false += 1
            if not a_failed:
                b_only += 1

        # (c) Full pipeline (all task oracles + fix-and-retest)
        rep_c = run_oracles(task, rec.code, runner=sandbox)
        ref_c = run_oracles(task, task.reference_solution, runner=sandbox)
        if not rep_c.passed:
            c_fail += 1
            if not ref_c.passed:
                c_false += 1
            provider = build_provider(f"{rec.provider}:{rec.model}")
            fix_prop = propose_fix(
                task,
                rec.code,
                rep_c,
                provider=provider,
                mode=resolved_mode,
                cache=cache,
                sandbox_runner=sandbox,
            )
            c_repair_attempted += 1
            if fix_prop.repair_succeeded:
                c_repair_succeeded += 1

    total = len(samples)
    summary = AblationSummary(
        source_run=str(raw_path),
        mode=resolved_mode,
        total_samples=total,
        configs={
            "baseline_no_llm": AblationConfigSummary(
                name="(a) Baseline (no LLM)",
                total_samples=total,
                failures_found=_rate_ci(a_fail, total),
                false_alarms=_rate_ci(a_false, total),
            ),
            "baseline_plus_llm_rules": AblationConfigSummary(
                name="(b) Baseline + LLM rules/dates",
                total_samples=total,
                failures_found=_rate_ci(b_fail, total),
                false_alarms=_rate_ci(b_false, total),
                llm_only_failures=_rate_ci(b_only, total),
            ),
            "full_pipeline": AblationConfigSummary(
                name="(c) Full pipeline + repair",
                total_samples=total,
                failures_found=_rate_ci(c_fail, total),
                false_alarms=_rate_ci(c_false, total),
                repair_success=_rate_ci(c_repair_succeeded, c_repair_attempted),
            ),
        },
    )

    (target_dir / "summary.json").write_text(
        json.dumps(summary.model_dump(mode="json"), indent=2),
        encoding="utf-8",
    )
    (target_dir / "summary.md").write_text(
        render_ablation_markdown(summary),
        encoding="utf-8",
    )
    return target_dir, summary


def ablate_main(args: Any) -> int:
    """CLI handler for `python -m expiry ablate`."""
    out_dir, summary = run_ablation(
        raw_jsonl_path=args.raw_jsonl,
        mode=args.mode,
        out_dir=args.out_dir,
        cache_dir=args.cache_dir,
        tasks_dir=args.tasks_dir,
        max_samples=args.max_samples,
    )
    print(f"Ablation complete ({summary.total_samples} samples): {out_dir}")
    for cfg in summary.configs.values():
        ff = cfg.failures_found
        fa = cfg.false_alarms
        print(
            f"  {cfg.name}: failures={ff.count}/{ff.total} ({ff.rate:.1%}), "
            f"false_alarms={fa.count}/{fa.total}"
        )
    return 0
