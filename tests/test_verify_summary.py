"""Unit tests for `python -m expiry verify-summary`."""

from __future__ import annotations

import json
import shutil
import time
from pathlib import Path

from expiry.cli import main
from expiry.verify_summary import (
    DEFAULT_BENCHMARK_RUN,
    DEFAULT_MUTATION_AFTER_RUN,
    verify_all_summaries,
)

REPO_RESULTS = Path("results")


def test_verify_summary_passes_on_committed_results_fast() -> None:
    started = time.perf_counter()
    results = verify_all_summaries(REPO_RESULTS)
    elapsed = time.perf_counter() - started

    assert len(results) == 6
    assert all(r.passed for r in results), [(r.name, r.first_diff) for r in results if not r.passed]
    assert elapsed < 30.0


def test_verify_summary_cli_exits_zero_on_committed_results(capsys) -> None:
    exit_code = main(["verify-summary"])
    out = capsys.readouterr().out

    assert exit_code == 0
    assert "[PASS] benchmark" in out
    assert "[PASS] mutation_before" in out
    assert "[PASS] mutation_after" in out
    assert "[PASS] mutation_holdout" in out
    assert "[PASS] ablation" in out
    assert "[PASS] repair_experiment" in out
    assert "Overall: PASS (6/6)" in out


def test_verify_summary_fails_when_committed_number_is_altered(
    tmp_path: Path,
    capsys,
) -> None:
    copied = tmp_path / "results"
    shutil.copytree(
        REPO_RESULTS / "runs" / DEFAULT_BENCHMARK_RUN,
        copied / "runs" / DEFAULT_BENCHMARK_RUN,
    )
    shutil.copytree(REPO_RESULTS / "mutation", copied / "mutation")
    shutil.copytree(REPO_RESULTS / "mutation_holdout", copied / "mutation_holdout")
    shutil.copytree(REPO_RESULTS / "ablation", copied / "ablation")
    shutil.copytree(REPO_RESULTS / "repair_experiment", copied / "repair_experiment")

    # Tamper with a single committed number in each table and confirm detection.
    # 1. Benchmark
    bench_summary = copied / "runs" / DEFAULT_BENCHMARK_RUN / "summary.json"
    data = json.loads(bench_summary.read_text(encoding="utf-8"))
    data["models"]["gemini-3.5-flash-lite"]["failed_runs"] = 99
    bench_summary.write_text(json.dumps(data, indent=2), encoding="utf-8")

    # 2. Holdout mutation
    holdout_summary = copied / "mutation_holdout" / "summary.json"
    hdata = json.loads(holdout_summary.read_text(encoding="utf-8"))
    hdata["killed"] = 16
    holdout_summary.write_text(json.dumps(hdata, indent=2), encoding="utf-8")

    # 3. Mutation before
    mut_before = copied / "mutation" / "summary.json"
    mdata = json.loads(mut_before.read_text(encoding="utf-8"))
    mdata["total_killed"] = 40
    mut_before.write_text(json.dumps(mdata, indent=2), encoding="utf-8")

    # 4. Mutation after
    mut_after = copied / "mutation" / DEFAULT_MUTATION_AFTER_RUN / "summary.json"
    madata = json.loads(mut_after.read_text(encoding="utf-8"))
    madata["overall_kill_rate"]["rate"] = 0.9999
    mut_after.write_text(json.dumps(madata, indent=2), encoding="utf-8")

    # 5. Ablation
    ablation_summary = copied / "ablation" / "summary.json"
    adata = json.loads(ablation_summary.read_text(encoding="utf-8"))
    adata["configs"]["full_pipeline"]["failures_found"]["rate"] = 0.5
    ablation_summary.write_text(json.dumps(adata, indent=2), encoding="utf-8")

    # 6. Repair experiment
    repair_summary = copied / "repair_experiment" / "summary.json"
    rdata = json.loads(repair_summary.read_text(encoding="utf-8"))
    rdata["succeeded_attempts"] = 3
    repair_summary.write_text(json.dumps(rdata, indent=2), encoding="utf-8")

    exit_code = main(["verify-summary", "--results-dir", str(copied)])
    out = capsys.readouterr().out

    assert exit_code == 1
    assert "Overall: FAIL (0/6)" in out
    assert "[FAIL] benchmark" in out and "failed_runs" in out
    assert "[FAIL] mutation_before" in out and "total_killed" in out
    assert "[FAIL] mutation_after" in out and "overall_kill_rate.rate" in out
    assert "[FAIL] mutation_holdout" in out and "killed" in out
    assert "[FAIL] ablation" in out and "failures_found.rate" in out
    assert "[FAIL] repair_experiment" in out and "succeeded_attempts" in out
