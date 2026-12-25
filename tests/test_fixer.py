"""Tests for fixer held-out retesting."""

from __future__ import annotations

from pathlib import Path

import pytest

from expiry.fixer import build_held_out_cases, propose_fix
from expiry.llm import DiskLLMCache, LLMProvider, LLMRequest
from expiry.oracles import run_oracles
from expiry.tasks import get_task


class _ScriptedFixProvider(LLMProvider):
    provider_name = "mock"

    def __init__(self, code_to_return: str) -> None:
        super().__init__(model="scripted-fixer")
        self.code_to_return = code_to_return

    def _generate_live(self, request: LLMRequest) -> str:
        return self.code_to_return

    def _generate_mock(self, request: LLMRequest) -> str:
        return self.code_to_return


def test_propose_fix_retests_original_and_held_out_cases(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr("expiry.sandbox.runner.docker_available", lambda: False)
    monkeypatch.setenv("ALLOW_UNSAFE_SUBPROCESS", "1")

    task = get_task("trial_expiry")
    initial_report = run_oracles(task, task.naive_solution)
    assert initial_report.passed is False

    held_out = build_held_out_cases(task)
    assert len(held_out) >= 1
    assert all(c.frozen_time not in {oc.frozen_time for oc in task.cases} for c in held_out)

    fixed_code = (
        "import datetime as dt\n"
        "def trial_expires_at(days: int) -> str:\n"
        "    return (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=days)).isoformat()\n"
    )
    provider = _ScriptedFixProvider(fixed_code)
    cache = DiskLLMCache(cache_dir=tmp_path / "cache")

    proposal = propose_fix(
        task,
        task.naive_solution,
        initial_report,
        provider=provider,
        mode="mock",
        cache=cache,
    )
    assert proposal.approved is False
    assert proposal.passed_original is True
    assert proposal.passed_held_out is True
    assert proposal.repair_succeeded is True
