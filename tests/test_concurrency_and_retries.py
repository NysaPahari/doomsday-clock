"""Tests for parallel sandbox limits, provider retry/backoff, and speedup reporting."""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import pytest

from expiry.bench import aggregate_records, render_summary_markdown
from expiry.llm import AnthropicProvider, DiskLLMCache
from expiry.oracles import OracleReport
from expiry.runner import EvaluationRecord
from expiry.sandbox import DockerSandboxRunner, SandboxRequest, SandboxResult


def test_sandbox_runner_enforces_max_concurrent_sandboxes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runner = DockerSandboxRunner(max_concurrent_sandboxes=2)

    def _slow_unlocked(request: SandboxRequest) -> SandboxResult:
        time.sleep(0.05)
        return SandboxResult(ok=True, status="ok", return_value=1)

    monkeypatch.setattr(runner, "_run_unlocked", _slow_unlocked)

    req = SandboxRequest(code="def f(): return 1", func_name="f")
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(runner.run, [req] * 6))

    assert len(results) == 6
    assert all(r.ok for r in results)
    assert runner.peak_concurrent_sandboxes <= 2


def test_anthropic_provider_retries_429_with_exponential_backoff(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    sleeps: list[float] = []
    attempts = 0

    def _fake_post(*args: object, **kwargs: object) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
        if attempts <= 2:
            return httpx.Response(429, request=req)
        return httpx.Response(
            200,
            request=req,
            json={
                "content": [{"type": "text", "text": "def solution():\n    return 1\n"}],
                "stop_reason": "end_turn",
                "usage": {"input_tokens": 50, "output_tokens": 12},
            },
        )

    monkeypatch.setattr(httpx, "post", _fake_post)
    provider = AnthropicProvider(
        model="claude-test",
        api_key="test-key",
        max_retries=3,
        backoff_base_seconds=0.5,
        sleep_fn=sleeps.append,
    )
    resp = provider.generate("hi", mode="live", cache=DiskLLMCache(tmp_path))
    assert attempts == 3
    assert sleeps == [0.5, 1.0]
    assert resp.input_tokens == 50
    assert resp.output_tokens == 12


def test_bench_reports_honest_parallel_speedup() -> None:
    records = [
        EvaluationRecord(
            task_id=f"task_{i}",
            model="m",
            provider="mock",
            sample_index=0,
            cache_key=f"k{i}",
            cached=False,
            mode="mock",
            code="def f(): return 1",
            passed=True,
            wall_time_ms=500,
            sandbox_latency_ms=400,
            llm_latency_ms=100,
            report=OracleReport(task_id=f"task_{i}", passed=True),
        )
        for i in range(4)
    ]
    summary = aggregate_records(
        records,
        run_id="par-run",
        mode="mock",
        task_ids=[f"task_{i}" for i in range(4)],
        samples=1,
        run_wall_time_ms=1000,
        jobs=2,
        max_sandboxes=2,
    )
    assert summary.jobs == 2
    assert summary.max_sandboxes == 2
    assert summary.parallel_speedup == 2.0
    md = render_summary_markdown(summary)
    assert "`--jobs 2` (max 2 parallel sandboxes)" in md
    assert "observed speed-up `2.00x`" in md
