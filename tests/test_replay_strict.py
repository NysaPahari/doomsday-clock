"""Tests proving strict replay mode never touches the network on cache miss."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest

from expiry.llm import (
    AnthropicProvider,
    DiskLLMCache,
    LLMCacheMissError,
    OpenAICompatibleProvider,
)


def test_strict_replay_cache_miss_never_calls_network_openai(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    def _forbid_network(*args: object, **kwargs: object) -> object:
        pytest.fail("Network layer (httpx.post) must never be called in replay mode")

    monkeypatch.setattr(httpx, "post", _forbid_network)
    provider = OpenAICompatibleProvider(model="gemini-3.5-flash-lite", api_key="unused")
    with pytest.raises(
        LLMCacheMissError,
        match="not in cache; run with LLM_MODE=live and your own key",
    ):
        provider.generate(
            "uncached prompt",
            mode="replay",
            cache=DiskLLMCache(tmp_path / "empty_cache"),
        )


def test_strict_replay_cache_miss_never_calls_network_anthropic(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    def _forbid_network(*args: object, **kwargs: object) -> object:
        pytest.fail("Network layer (httpx.post) must never be called in replay mode")

    monkeypatch.setattr(httpx, "post", _forbid_network)
    provider = AnthropicProvider(model="claude-test", api_key="unused")
    with pytest.raises(
        LLMCacheMissError,
        match="not in cache; run with LLM_MODE=live and your own key",
    ):
        provider.generate(
            "uncached prompt",
            mode="replay",
            cache=DiskLLMCache(tmp_path / "empty_cache"),
        )
