"""Unit tests for the generate-and-evaluate pipeline."""

from __future__ import annotations

from pathlib import Path

import pytest

from expiry.llm import DiskLLMCache, MockLLMProvider
from expiry.runner import EvaluationRecord, evaluate_task_with_llm, strip_code_fences
from expiry.tasks import get_task


def test_strip_code_fences() -> None:
    fenced = "Here is the code:\n```python\ndef f():\n    return 1\n```\n"
    assert strip_code_fences(fenced) == "def f():\n    return 1"
    plain = "def f():\n    return 1"
    assert strip_code_fences(plain) == plain


def test_evaluate_task_with_llm_mock_mode(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr("expiry.sandbox.runner.docker_available", lambda: False)
    monkeypatch.setenv("ALLOW_UNSAFE_SUBPROCESS", "1")

    task = get_task("add_months")
    provider = MockLLMProvider(model="mock-v1")
    cache = DiskLLMCache(cache_dir=tmp_path)

    record = evaluate_task_with_llm(task, provider, mode="mock", cache=cache)
    assert isinstance(record, EvaluationRecord)
    assert record.task_id == "add_months"
    assert record.passed is False
    assert "B" in record.failed_oracles
    assert record.earliest_failing_date is not None
