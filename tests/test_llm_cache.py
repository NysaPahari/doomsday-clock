"""Unit tests for LLM cache, secret scrubber, and mode resolution."""

from __future__ import annotations

from pathlib import Path

import pytest

from expiry.llm import (
    DiskLLMCache,
    LLMConfigurationError,
    LLMRequest,
    LLMResponse,
    compute_cache_key,
    get_llm_mode,
    request_cache_key,
    scrub_secrets,
)


def test_secret_scrubber_redacts_keys_and_tokens() -> None:
    raw = (
        "ANTHROPIC_API_KEY=sk-ant-1234567890abcdef\n"
        "OPENAI_API_KEY=sk-proj-abcdef1234567890xyz\n"
        "Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9\n"
        "token=my_super_secret_token_123\n"
        "Keep normal code: def add(a, b): return a + b"
    )
    cleaned = scrub_secrets(raw)
    assert "sk-ant-" not in cleaned
    assert "sk-proj-" not in cleaned
    assert "eyJhbGci" not in cleaned
    assert "my_super_secret_token_123" not in cleaned
    assert "def add(a, b): return a + b" in cleaned


def test_cache_key_is_deterministic_and_sensitive_to_inputs() -> None:
    k1 = compute_cache_key("anthropic", "claude-3-5-sonnet", "hello", {"a": 1, "b": 2})
    k2 = compute_cache_key("anthropic", "claude-3-5-sonnet", "hello", {"b": 2, "a": 1})
    k3 = compute_cache_key("openai", "claude-3-5-sonnet", "hello", {"a": 1, "b": 2})
    assert k1 == k2
    assert k1 != k3


def test_disk_cache_roundtrip(tmp_path: Path) -> None:
    cache = DiskLLMCache(cache_dir=tmp_path)
    req = LLMRequest(provider="openai", model="gpt-test", prompt="Write add(a, b)")
    key = request_cache_key(req)
    assert cache.get(key) is None

    resp = LLMResponse(
        provider="openai",
        model="gpt-test",
        content="def add(a, b): return a + b",
        cache_key=key,
        mode="live",
    )
    cache.put(resp)

    loaded = cache.get(key)
    assert loaded is not None
    assert loaded.cached is True
    assert loaded.content == resp.content


def test_get_llm_mode_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LLM_MODE", raising=False)
    assert get_llm_mode() == "mock"
    monkeypatch.setenv("LLM_MODE", "replay")
    assert get_llm_mode() == "replay"
    with pytest.raises(LLMConfigurationError, match="Invalid LLM_MODE"):
        get_llm_mode("invalid")
