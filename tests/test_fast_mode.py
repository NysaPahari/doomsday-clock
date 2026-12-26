"""Tests for `--fast` (baseline + <=1 LLM call/sample) and `--no-llm` check CLI."""

from __future__ import annotations

from pathlib import Path

import pytest

from expiry.bench import run_benchmark
from expiry.fast import run_check_file
from expiry.llm import DiskLLMCache, LLMProvider, LLMRequest
from expiry.tasks import get_task


class _CountingProvider(LLMProvider):
    provider_name = "counting"

    def __init__(self) -> None:
        super().__init__(model="counting-test")
        self.calls = 0

    def _generate_live(self, request: LLMRequest) -> str:
        self.calls += 1
        return "Function `buggy_leap` crashes on 2028-02-29 due to ValueError."


def test_check_file_no_llm_makes_zero_llm_calls(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr("expiry.sandbox.runner.docker_available", lambda: False)
    monkeypatch.setenv("ALLOW_UNSAFE_SUBPROCESS", "1")

    script = tmp_path / "buggy.py"
    script.write_text(
        "import datetime as dt\n"
        "def buggy_leap():\n"
        "    t = dt.date.today()\n"
        "    return dt.date(t.year + 1, t.month, t.day).isoformat()\n",
        encoding="utf-8",
    )
    provider = _CountingProvider()
    res = run_check_file(
        script,
        no_llm=True,
        provider=provider,
        mode="live",
        cache=DiskLLMCache(tmp_path / "cache"),
    )
    assert res.check_mode == "no-llm"
    assert res.passed is False
    assert res.earliest_failing_date is not None
    assert "2028-02-29" in res.earliest_failing_date
    assert res.llm_calls_made == 0
    assert provider.calls == 0


def test_check_file_fast_mode_makes_at_most_one_llm_call(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr("expiry.sandbox.runner.docker_available", lambda: False)
    monkeypatch.setenv("ALLOW_UNSAFE_SUBPROCESS", "1")

    script = tmp_path / "buggy.py"
    script.write_text(
        "import datetime as dt\n"
        "def buggy_leap():\n"
        "    t = dt.date.today()\n"
        "    return dt.date(t.year + 1, t.month, t.day).isoformat()\n",
        encoding="utf-8",
    )
    provider = _CountingProvider()
    res = run_check_file(
        script,
        fast=True,
        provider=provider,
        mode="live",
        cache=DiskLLMCache(tmp_path / "cache"),
    )
    assert res.check_mode == "fast"
    assert res.passed is False
    assert res.llm_calls_made == 1
    assert provider.calls == 1
    assert res.impact is not None


def test_bench_fast_disables_extra_repair_calls(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr("expiry.sandbox.runner.docker_available", lambda: False)
    monkeypatch.setenv("ALLOW_UNSAFE_SUBPROCESS", "1")

    task = get_task("add_months")
    out_dir, summary = run_benchmark(
        models=["mock:fast-test"],
        samples=1,
        tasks=[task],
        mode="mock",
        out_dir=tmp_path / "bench",
        cache_dir=tmp_path / "cache",
        repair=True,
        fast=True,
        jobs=1,
    )
    assert (out_dir / "summary.md").is_file()
    ms = summary.models["fast-test"]
    assert ms.repair_success_rate.total == 0
