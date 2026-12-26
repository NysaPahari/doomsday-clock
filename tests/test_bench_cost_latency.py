"""Tests for benchmark cost, token, wall-clock, and sandbox-vs-model latency reporting."""

from __future__ import annotations

from expiry.bench import aggregate_records, render_summary_markdown
from expiry.llm import ModelPrice, PriceTable
from expiry.oracles import OracleReport
from expiry.runner import EvaluationRecord


def _sample_record(
    *,
    task_id: str,
    model: str,
    input_tokens: int,
    output_tokens: int,
    llm_ms: int,
    sandbox_ms: int,
    cached: bool = False,
) -> EvaluationRecord:
    return EvaluationRecord(
        task_id=task_id,
        model=model,
        provider="test",
        sample_index=0,
        cache_key=f"{model}-{task_id}",
        cached=cached,
        mode="replay",
        code="def f(): return 1\n",
        passed=True,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        llm_latency_ms=llm_ms,
        sandbox_latency_ms=sandbox_ms,
        wall_time_ms=llm_ms + sandbox_ms,
        report=OracleReport(task_id=task_id, passed=True),
    )


def test_bench_summary_includes_cost_and_latency_sections() -> None:
    records = [
        _sample_record(
            task_id="add_months",
            model="model-a",
            input_tokens=1000,
            output_tokens=500,
            llm_ms=300,
            sandbox_ms=700,
        ),
        _sample_record(
            task_id="calculate_age",
            model="model-a",
            input_tokens=2000,
            output_tokens=500,
            llm_ms=100,
            sandbox_ms=900,
            cached=True,
        ),
    ]
    prices = PriceTable(
        models={
            "model-a": ModelPrice(
                input_per_1m_usd=1.0,
                output_per_1m_usd=2.0,
                verified=True,
            )
        }
    )
    summary = aggregate_records(
        records,
        run_id="test-run",
        mode="replay",
        task_ids=["add_months", "calculate_age"],
        samples=1,
        price_table=prices,
        run_wall_time_ms=1500,
    )

    rc = summary.run_cost_latency
    assert rc.input_tokens == 3000
    assert rc.output_tokens == 1000
    assert rc.total_tokens == 4000
    assert rc.wall_time_ms == 1500
    assert rc.sandbox_time_share == 0.8
    assert rc.llm_time_share == 0.2
    assert rc.cache_hits == 1
    assert rc.cache_misses == 1
    # 3000/1e6 * 1.0 + 1000/1e6 * 2.0 = 0.003 + 0.002 = 0.005
    assert rc.estimated_cost_usd == 0.005

    md = render_summary_markdown(summary)
    assert "## Cost & Latency" in md
    assert "### Per Model" in md
    assert "### Per Task" in md
    assert "80.0% sandbox" in md
    assert "20.0% model" in md
    assert "$0.005000" in md
    assert "`add_months`" in md
    assert "`calculate_age`" in md
