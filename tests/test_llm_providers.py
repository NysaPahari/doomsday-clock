"""Unit tests for Anthropic, OpenAI-compatible, and mock LLM providers."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx
import pytest

from expiry.llm import (
    AnthropicProvider,
    DiskLLMCache,
    LLMCacheMissError,
    LLMConfigurationError,
    MockLLMProvider,
    OpenAICompatibleProvider,
    build_provider,
)


def test_build_provider_routes_specs(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_MODEL", "claude-test")
    monkeypatch.setenv("OPENAI_MODEL", "gpt-test")

    assert isinstance(build_provider("anthropic"), AnthropicProvider)
    assert build_provider("anthropic").model == "claude-test"
    assert isinstance(build_provider("openai"), OpenAICompatibleProvider)
    assert build_provider("openai").model == "gpt-test"
    assert isinstance(build_provider("mock:demo"), MockLLMProvider)


def test_mock_and_replay_modes_use_disk_cache(tmp_path: Path) -> None:
    cache = DiskLLMCache(cache_dir=tmp_path)
    provider = MockLLMProvider(model="mock-v1")

    with pytest.raises(LLMCacheMissError):
        provider.generate("Write fn", mode="replay", cache=cache)

    first = provider.generate("Write fn", params={"entrypoint": "fn"}, mode="mock", cache=cache)
    assert first.cached is False
    assert first.mode == "mock"
    assert "def fn(" in first.content

    replayed = provider.generate(
        "Write fn", params={"entrypoint": "fn"}, mode="replay", cache=cache
    )
    assert replayed.cached is True
    assert replayed.content == first.content


def test_live_providers_scrub_secrets_and_use_temperature_zero(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    captured: list[dict[str, Any]] = []

    def fake_post(url: str, *, headers: dict[str, str], json: dict[str, Any], timeout: float):
        captured.append({"url": url, "headers": headers, "json": json})
        req = httpx.Request("POST", url)
        if "messages" in url:
            return httpx.Response(
                200,
                json={"content": [{"type": "text", "text": "def f(): return 1"}]},
                request=req,
            )
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "def f(): return 2"}}]},
            request=req,
        )

    monkeypatch.setattr(httpx, "post", fake_post)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-secretkey123456")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-proj-secretkey123456")

    cache = DiskLLMCache(cache_dir=tmp_path)
    anth = AnthropicProvider(model="claude-test")
    anth_res = anth.generate("Prompt with sk-ant-1234567890abcdef", mode="live", cache=cache)
    assert anth_res.content == "def f(): return 1"
    assert captured[0]["json"]["temperature"] == 0.0
    assert "sk-ant-1234567890abcdef" not in captured[0]["json"]["messages"][0]["content"]

    oai = OpenAICompatibleProvider(model="gpt-test")
    oai_res = oai.generate("Prompt with sk-proj-abcdef1234567890", mode="live", cache=cache)
    assert oai_res.content == "def f(): return 2"
    assert captured[1]["json"]["temperature"] == 0.0
    assert "sk-proj-abcdef1234567890" not in captured[1]["json"]["messages"][0]["content"]


def test_missing_api_key_raises_in_live_mode(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    cache = DiskLLMCache(cache_dir=tmp_path)
    anth = AnthropicProvider(model="claude-test")

    with pytest.raises(LLMConfigurationError, match="ANTHROPIC_API_KEY"):
        anth.generate("hello", mode="live", cache=cache)


def test_independent_benchmark_samples_create_separate_cache_entries(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from expiry.llm import LLMProvider, LLMRequest
    from expiry.runner import evaluate_task_with_llm
    from expiry.tasks import get_task

    monkeypatch.setattr("expiry.sandbox.runner.docker_available", lambda: False)
    monkeypatch.setenv("ALLOW_UNSAFE_SUBPROCESS", "1")

    seen_temperatures: list[float] = []

    class _RecordingMockProvider(LLMProvider):
        provider_name = "mock"

        def __init__(self) -> None:
            super().__init__(model="recording-mock")

        def _generate_live(self, request: LLMRequest) -> str:
            return self._generate_mock(request)

        def _generate_mock(self, request: LLMRequest) -> str:
            seen_temperatures.append(request.temperature)
            idx = request.params.get("sample_index", 0)
            return f"def add_months(start_date, months):\n    return '2028-02-2{idx}'\n"

    task = get_task("add_months")
    provider = _RecordingMockProvider()
    cache = DiskLLMCache(cache_dir=tmp_path)

    records = [
        evaluate_task_with_llm(task, provider, sample_index=i, mode="mock", cache=cache)
        for i in (1, 2, 3)
    ]
    keys = {r.cache_key for r in records}
    assert len(keys) == 3
    assert len(list(tmp_path.glob("*.json"))) == 3
    assert seen_temperatures == [1.0, 1.0, 1.0]


def test_openai_provider_retries_429_with_exponential_backoff(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    attempts = 0
    delays: list[float] = []

    def fake_post(url: str, *, headers: dict[str, str], json: dict[str, Any], timeout: float):
        nonlocal attempts
        attempts += 1
        req = httpx.Request("POST", url)
        if attempts < 3:
            return httpx.Response(429, json={"error": "rate_limited"}, request=req)
        assert json["reasoning_effort"] == "medium"
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": "```python\ndef f(): return 1\n```"},
                    }
                ],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            },
            request=req,
        )

    monkeypatch.setattr(httpx, "post", fake_post)
    monkeypatch.setenv("OPENAI_API_KEY", "test-key-placeholder")

    provider = OpenAICompatibleProvider(
        model="gemini-helium",
        backoff_base_seconds=0.5,
        sleep_fn=delays.append,
    )
    assert provider.base_url == "https://generativelanguage.googleapis.com/v1beta/openai"

    cache = DiskLLMCache(cache_dir=tmp_path)
    resp = provider.generate("Write f", reasoning_effort="medium", mode="live", cache=cache)
    assert attempts == 3
    assert delays == [0.5, 1.0]
    assert resp.blocked_or_empty is False
    assert resp.usage == {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}
    assert resp.input_tokens == 10
    assert resp.output_tokens == 5
    assert resp.latency_ms is not None and resp.latency_ms >= 0


def test_empty_or_blocked_response_records_failed_generation_without_crashing(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from expiry.llm import LLMProvider, LLMRequest
    from expiry.runner import evaluate_task_with_llm
    from expiry.tasks import get_task

    class _EmptyMockProvider(LLMProvider):
        provider_name = "mock"

        def __init__(self) -> None:
            super().__init__(model="gemini-4-neon")

        def _generate_live(self, request: LLMRequest) -> str:
            return ""

        def _generate_mock(self, request: LLMRequest) -> str:
            return "   "

    task = get_task("add_months")
    provider = _EmptyMockProvider()
    cache = DiskLLMCache(cache_dir=tmp_path)

    rec = evaluate_task_with_llm(task, provider, mode="mock", cache=cache)
    assert rec.status == "generation_error"
    assert rec.passed is False
    assert rec.model == "gemini-4-neon"
    assert rec.failed_oracles == []
    assert rec.generation_error is not None
    assert "Empty or blocked" in rec.generation_error


def test_replay_mode_cache_miss_raises_clear_error_and_never_calls_network(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    def fail_if_called(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("Network must never be called in replay mode")

    monkeypatch.setattr(httpx, "post", fail_if_called)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    provider = OpenAICompatibleProvider(model="gemini-3.5-flash-lite")
    cache = DiskLLMCache(cache_dir=tmp_path)

    with pytest.raises(
        LLMCacheMissError,
        match="not in cache; run with LLM_MODE=live and your own key",
    ):
        provider.generate("uncached prompt", mode="replay", cache=cache)
