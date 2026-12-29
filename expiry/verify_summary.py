"""Instant offline verification of committed summary.json tables against raw data.

Recomputes every summary table (benchmark, mutation before/after, independent
holdout mutation, ablation, and repair experiment) from committed raw records
with zero Docker containers and zero network calls.
"""

from __future__ import annotations

import argparse
import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from expiry.bench import aggregate_records, wilson_interval
from expiry.runner import EvaluationRecord

DEFAULT_BENCHMARK_RUN = "20261228T144244Z"
DEFAULT_MUTATION_AFTER_RUN = "20261227T131532Z_same_mutants"


@dataclass(frozen=True)
class TableVerification:
    """Verification result for a single committed summary table."""

    name: str
    summary_path: str
    passed: bool
    first_diff: str | None = None


def _find_first_diff(committed: Any, recomputed: Any, path: str = "") -> str | None:
    """Recursively compare two JSON-compatible structures and return the first mismatch."""
    if isinstance(committed, dict) and isinstance(recomputed, dict):
        all_keys = list(dict.fromkeys([*committed.keys(), *recomputed.keys()]))
        for key in all_keys:
            child_path = f"{path}.{key}" if path else str(key)
            if key not in committed:
                return f"{child_path}: missing in committed, recomputed={recomputed[key]!r}"
            if key not in recomputed:
                return f"{child_path}: extra in committed={committed[key]!r}, missing in recomputed"
            diff = _find_first_diff(committed[key], recomputed[key], child_path)
            if diff is not None:
                return diff
        return None

    if isinstance(committed, list) and isinstance(recomputed, list):
        if len(committed) != len(recomputed):
            return f"{path}: length committed={len(committed)}, recomputed={len(recomputed)}"
        for idx, (c_item, r_item) in enumerate(zip(committed, recomputed, strict=True)):
            diff = _find_first_diff(c_item, r_item, f"{path}[{idx}]")
            if diff is not None:
                return diff
        return None

    if isinstance(committed, bool) != isinstance(recomputed, bool):
        return f"{path}: committed={committed!r}, recomputed={recomputed!r}"

    if isinstance(committed, (int, float)) and isinstance(recomputed, (int, float)):
        if abs(float(committed) - float(recomputed)) > 1e-9:
            return f"{path}: committed={committed!r}, recomputed={recomputed!r}"
        return None

    if committed != recomputed:
        return f"{path}: committed={committed!r}, recomputed={recomputed!r}"
    return None


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def verify_benchmark_table(
    results_dir: Path,
    run_id: str = DEFAULT_BENCHMARK_RUN,
) -> TableVerification:
    """Recompute the benchmark summary from raw.jsonl and compare to summary.json."""
    run_dir = results_dir / "runs" / run_id
    summary_path = run_dir / "summary.json"
    raw_path = run_dir / "raw.jsonl"
    name = f"benchmark ({run_id})"

    if not summary_path.exists() or not raw_path.exists():
        return TableVerification(
            name=name,
            summary_path=str(summary_path),
            passed=False,
            first_diff=f"Missing required files in {run_dir}",
        )

    committed = _load_json(summary_path)
    records = [
        EvaluationRecord.model_validate_json(line)
        for line in raw_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    run_wall_ms = committed.get("run_cost_latency", {}).get("wall_time_ms")
    recomputed = aggregate_records(
        records,
        run_id=committed["run_id"],
        mode=committed["mode"],
        task_ids=committed["tasks"],
        samples=committed["samples"],
        suite=committed.get("suite", "core"),
        run_wall_time_ms=run_wall_ms,
        jobs=committed.get("jobs", 1),
        max_sandboxes=committed.get("max_sandboxes"),
    ).model_dump(mode="json")

    diff = _find_first_diff(committed, recomputed)
    return TableVerification(
        name=name,
        summary_path=str(summary_path),
        passed=diff is None,
        first_diff=diff,
    )


def verify_mutation_table(
    summary_path: Path,
    *,
    name: str,
) -> TableVerification:
    """Recompute AST mutation totals, Wilson CIs, and oracle counts from per_task/survivors."""
    if not summary_path.exists():
        return TableVerification(
            name=name,
            summary_path=str(summary_path),
            passed=False,
            first_diff=f"Missing file: {summary_path}",
        )

    committed = _load_json(summary_path)
    per_task = committed.get("per_task", [])
    survivors = committed.get("survivors", [])

    recomputed_per_task: list[dict[str, Any]] = []
    total_generated = 0
    total_killed = 0
    total_survived = 0
    oracle_totals = {"A": 0, "B": 0, "C": 0, "D": 0}

    for entry in per_task:
        killed = int(entry["killed"])
        survived = int(entry["survived"])
        generated = killed + survived
        total_generated += generated
        total_killed += killed
        total_survived += survived

        task_oracles = entry.get("killed_by_oracle", {})
        for key in ("A", "B", "C", "D"):
            oracle_totals[key] += int(task_oracles.get(key, 0))

        recomputed_per_task.append(
            {
                "task_id": entry["task_id"],
                "generated": generated,
                "killed": killed,
                "survived": survived,
                "kill_rate": {
                    "count": killed,
                    "total": generated,
                    "rate": round(killed / generated, 4) if generated else 0.0,
                    "ci_95": list(wilson_interval(killed, generated)),
                },
                "killed_by_oracle": {k: int(task_oracles.get(k, 0)) for k in ("A", "B", "C", "D")},
            }
        )

    recomputed_top = {
        "total_generated": total_generated,
        "total_killed": total_killed,
        "total_survived": len(survivors),
        "overall_kill_rate": {
            "count": total_killed,
            "total": total_generated,
            "rate": round(total_killed / total_generated, 4) if total_generated else 0.0,
            "ci_95": list(wilson_interval(total_killed, total_generated)),
        },
        "killed_by_oracle": oracle_totals,
        "per_task": recomputed_per_task,
    }
    committed_top = {k: committed.get(k) for k in recomputed_top}

    if total_survived != len(survivors):
        return TableVerification(
            name=name,
            summary_path=str(summary_path),
            passed=False,
            first_diff=(
                f"total_survived: sum(per_task.survived)={total_survived}, "
                f"len(survivors)={len(survivors)}"
            ),
        )

    diff = _find_first_diff(committed_top, recomputed_top)
    return TableVerification(
        name=name,
        summary_path=str(summary_path),
        passed=diff is None,
        first_diff=diff,
    )


def verify_holdout_mutation_table(results_dir: Path) -> TableVerification:
    """Recompute independent holdout mutation stats from per-mutant raw results."""
    summary_path = results_dir / "mutation_holdout" / "summary.json"
    name = "mutation_holdout"

    if not summary_path.exists():
        return TableVerification(
            name=name,
            summary_path=str(summary_path),
            passed=False,
            first_diff=f"Missing file: {summary_path}",
        )

    committed = _load_json(summary_path)
    raw_results = committed.get("results", [])

    total = len(raw_results)
    killed = sum(1 for item in raw_results if item.get("killed") is True)
    survived = total - killed
    killed_by_oracle = {
        oracle: sum(1 for item in raw_results if oracle in (item.get("killed_by") or []))
        for oracle in ("A", "B", "C", "D")
    }

    recomputed = {
        "total": total,
        "killed": killed,
        "survived": survived,
        "kill_rate": round(killed / total, 4) if total else 0.0,
        "ci_95": list(wilson_interval(killed, total)),
        "killed_by_oracle": killed_by_oracle,
    }
    committed_subset = {k: committed.get(k) for k in recomputed}
    diff = _find_first_diff(committed_subset, recomputed)
    return TableVerification(
        name=name,
        summary_path=str(summary_path),
        passed=diff is None,
        first_diff=diff,
    )


def verify_ablation_table(results_dir: Path) -> TableVerification:
    """Recompute ablation rates and Wilson 95% CIs from committed counts and check consistency."""
    summary_path = results_dir / "ablation" / "summary.json"
    name = "ablation"

    if not summary_path.exists():
        return TableVerification(
            name=name,
            summary_path=str(summary_path),
            passed=False,
            first_diff=f"Missing file: {summary_path}",
        )

    committed = _load_json(summary_path)
    total_samples = int(committed["total_samples"])
    configs = committed.get("configs", {})

    recomputed_configs: dict[str, Any] = {}
    for cfg_key, cfg in configs.items():
        recomputed_cfg: dict[str, Any] = {
            "name": cfg["name"],
            "total_samples": total_samples,
        }
        for metric_key in ("failures_found", "false_alarms", "llm_only_failures", "repair_success"):
            metric = cfg.get(metric_key)
            if metric is None:
                recomputed_cfg[metric_key] = None
                continue
            count = int(metric["count"])
            if metric_key == "repair_success":
                expected_total = int(cfg["failures_found"]["count"])
            else:
                expected_total = total_samples
            recomputed_cfg[metric_key] = {
                "count": count,
                "total": expected_total,
                "rate": round(count / expected_total, 4) if expected_total else 0.0,
                "ci_95": list(wilson_interval(count, expected_total)),
            }
        recomputed_configs[cfg_key] = recomputed_cfg

    diff = _find_first_diff(configs, recomputed_configs, path="configs")
    return TableVerification(
        name=name,
        summary_path=str(summary_path),
        passed=diff is None,
        first_diff=diff,
    )


def verify_repair_experiment_table(results_dir: Path) -> TableVerification:
    """Recompute repair experiment counts and success rate from raw attempts."""
    summary_path = results_dir / "repair_experiment" / "summary.json"
    name = "repair_experiment"

    if not summary_path.exists():
        return TableVerification(
            name=name,
            summary_path=str(summary_path),
            passed=False,
            first_diff=f"Missing file: {summary_path}",
        )

    committed = _load_json(summary_path)
    attempts = committed.get("attempts", [])

    not_run_quota = sum(1 for a in attempts if a.get("status") == "not run (quota)")
    completed = [a for a in attempts if a.get("status") != "not run (quota)"]
    completed_count = len(completed)
    succeeded_count = sum(1 for a in completed if a.get("repair_succeeded") is True)
    success_rate = round(succeeded_count / completed_count, 4) if completed_count else 0.0

    recomputed = {
        "completed_attempts": completed_count,
        "succeeded_attempts": succeeded_count,
        "not_run_quota_attempts": not_run_quota,
        "success_rate_over_completed": success_rate,
    }
    committed_subset = {k: committed.get(k) for k in recomputed}
    diff = _find_first_diff(committed_subset, recomputed)
    return TableVerification(
        name=name,
        summary_path=str(summary_path),
        passed=diff is None,
        first_diff=diff,
    )


def verify_all_summaries(
    results_dir: Path = Path("results"),
    *,
    benchmark_run: str = DEFAULT_BENCHMARK_RUN,
    mutation_after_run: str = DEFAULT_MUTATION_AFTER_RUN,
) -> list[TableVerification]:
    """Verify all committed summary tables offline with zero Docker and zero network."""
    return [
        verify_benchmark_table(results_dir, run_id=benchmark_run),
        verify_mutation_table(
            results_dir / "mutation" / "summary.json",
            name="mutation_before",
        ),
        verify_mutation_table(
            results_dir / "mutation" / mutation_after_run / "summary.json",
            name=f"mutation_after ({mutation_after_run})",
        ),
        verify_holdout_mutation_table(results_dir),
        verify_ablation_table(results_dir),
        verify_repair_experiment_table(results_dir),
    ]


def verify_summary_main(args: argparse.Namespace) -> int:
    """CLI handler for `python -m expiry verify-summary`."""
    started = time.perf_counter()
    results = verify_all_summaries(
        results_dir=Path(args.results_dir),
        benchmark_run=args.benchmark_run,
        mutation_after_run=args.mutation_after_run,
    )
    elapsed = time.perf_counter() - started

    for item in results:
        tag = "PASS" if item.passed else "FAIL"
        if item.passed:
            print(f"[{tag}] {item.name} ({item.summary_path})")
        else:
            print(f"[{tag}] {item.name} ({item.summary_path}) — {item.first_diff}")

    passed_count = sum(1 for r in results if r.passed)
    overall = "PASS" if passed_count == len(results) else "FAIL"
    print(f"Overall: {overall} ({passed_count}/{len(results)}) in {elapsed:.2f}s")
    return 0 if passed_count == len(results) else 1
