"""Tests ensuring the reference solution and held-out dates never leak into fixer prompts."""

from __future__ import annotations

from pathlib import Path

import pytest

from expiry.fixer import HELD_OUT_DATES, build_fixer_prompt, propose_fix
from expiry.llm import DiskLLMCache, LLMProvider, LLMRequest
from expiry.oracles import OracleFinding, OracleReport
from expiry.tasks import load_tasks_dir


class _SpyFixerProvider(LLMProvider):
    provider_name = "mock"

    def __init__(self) -> None:
        super().__init__(model="spy-fixer")
        self.requests: list[LLMRequest] = []

    def _generate_live(self, request: LLMRequest) -> str:
        self.requests.append(request)
        return "def stub(): return None"

    def _generate_mock(self, request: LLMRequest) -> str:
        self.requests.append(request)
        return "def stub(): return None"


def test_build_fixer_prompt_excludes_reference_and_passing_cases() -> None:
    tasks = load_tasks_dir()
    base_task = tasks[0]
    sentinel = "UNIQUE_REFERENCE_SENTINEL_DO_NOT_LEAK_998877"
    task = base_task.model_copy(
        update={
            "reference_solution": f"# {sentinel}\n{base_task.reference_solution}",
        }
    )

    report = OracleReport(
        task_id=task.id,
        passed=False,
        findings=[
            OracleFinding(
                oracle="B",
                passed=True,
                case_name="passing_case_should_not_appear",
                frozen_time="2027-01-01T00:00:00+00:00",
                tz="UTC",
                message="Output matches reference solution",
            ),
            OracleFinding(
                oracle="B",
                passed=False,
                case_name="failing_case_only",
                frozen_time="2028-02-29T12:00:00+00:00",
                tz="UTC",
                message="Output mismatch",
            ),
        ],
    )

    prompt = build_fixer_prompt(task, task.naive_solution, report)
    assert sentinel not in prompt
    assert task.reference_solution.strip() not in prompt
    assert "passing_case_should_not_appear" not in prompt
    assert "failing_case_only" in prompt
    for held_out_ts in HELD_OUT_DATES:
        assert held_out_ts not in prompt


def test_propose_fix_never_sends_reference_to_provider(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr("expiry.sandbox.runner.docker_available", lambda: False)
    monkeypatch.setenv("ALLOW_UNSAFE_SUBPROCESS", "1")

    base_task = load_tasks_dir()[0]
    sentinel = "SECRET_REFERENCE_SOLUTION_LINE_42"
    task = base_task.model_copy(
        update={
            "reference_solution": f"# {sentinel}\n{base_task.reference_solution}",
        }
    )
    report = OracleReport(
        task_id=task.id,
        passed=False,
        findings=[
            OracleFinding(
                oracle="B",
                passed=False,
                case_name="c1",
                frozen_time="2028-02-29T12:00:00+00:00",
                tz="UTC",
                message="Mismatch",
            )
        ],
    )

    spy = _SpyFixerProvider()
    cache = DiskLLMCache(cache_dir=tmp_path / "cache")
    propose_fix(task, task.naive_solution, report, provider=spy, mode="mock", cache=cache)

    assert len(spy.requests) == 1
    req = spy.requests[0]
    assert sentinel not in req.prompt
    assert sentinel not in (req.system_prompt or "")
    assert sentinel not in repr(req.params)
    for held_out_ts in HELD_OUT_DATES:
        assert held_out_ts not in req.prompt
