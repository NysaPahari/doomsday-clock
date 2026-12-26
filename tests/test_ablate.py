"""Tests for the three-way ablation experiment (`expiry/ablate.py`)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from expiry.ablate import run_ablation
from expiry.oracles import OracleReport
from expiry.runner import EvaluationRecord
from expiry.tasks import get_task


def test_ablation_three_way_comparison_and_summary(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr("expiry.sandbox.runner.docker_available", lambda: False)
    monkeypatch.setenv("ALLOW_UNSAFE_SUBPROCESS", "1")

    task_a = get_task("calculate_age")
    task_b = get_task("add_months")

    raw_path = tmp_path / "raw.jsonl"
    records = [
        EvaluationRecord(
            task_id=task_a.id,
            model="mock-ablate",
            provider="mock",
            sample_index=0,
            cache_key="k1",
            mode="mock",
            code=task_a.naive_solution,
            passed=False,
            failed_oracles=["B"],
            report=OracleReport(task_id=task_a.id, passed=False),
        ),
        EvaluationRecord(
            task_id=task_b.id,
            model="mock-ablate",
            provider="mock",
            sample_index=0,
            cache_key="k2",
            mode="mock",
            code=task_b.reference_solution,
            passed=True,
            failed_oracles=[],
            report=OracleReport(task_id=task_b.id, passed=True),
        ),
    ]
    raw_path.write_text(
        "\n".join(json.dumps(r.model_dump(mode="json")) for r in records) + "\n",
        encoding="utf-8",
    )

    out_dir, summary = run_ablation(
        raw_jsonl_path=raw_path,
        mode="mock",
        out_dir=tmp_path / "ablation",
        cache_dir=tmp_path / "cache",
    )
    assert summary.total_samples == 2
    assert set(summary.configs.keys()) == {
        "baseline_no_llm",
        "baseline_plus_llm_rules",
        "full_pipeline",
    }
    assert summary.configs["full_pipeline"].failures_found.count == 1
    assert summary.configs["full_pipeline"].false_alarms.count == 0
    assert (out_dir / "summary.json").is_file()
    md = (out_dir / "summary.md").read_text(encoding="utf-8")
    assert "Wilson CI" in md
    assert "False Alarms" in md
