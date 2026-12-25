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
    assert seen_temperatures == [0.7, 0.7, 0.7]
