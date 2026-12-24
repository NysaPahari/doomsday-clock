"""Unit tests for the plain-language failure impact explainer."""

from __future__ import annotations

from pathlib import Path

from expiry.explainer import explain_failure
from expiry.llm import DiskLLMCache, MockLLMProvider


def test_explain_failure_mock_returns_single_sentence_and_scrubs_secrets() -> None:
    sentence = explain_failure(
        "next_renewal_date",
        oracle="A",
        frozen_time="2028-02-29T12:00:00+00:00",
        error_message="ValueError with key sk-ant-secretvalue123456",
        mode="mock",
    )
    assert sentence.endswith(".")
    assert "next_renewal_date" in sentence
    assert "2028-02-29T12:00:00+00:00" in sentence
    assert "sk-ant-secretvalue123456" not in sentence


def test_explain_failure_replay_uses_cache(tmp_path: Path) -> None:
    cache = DiskLLMCache(cache_dir=tmp_path)
    provider = MockLLMProvider(model="mock-v1")
    # Seed cache via live/mock-backed provider? Seed directly with provider.generate.
    prompt = (
        "In ONE plain-language sentence, explain the real-world user/business impact when "
        "Python function `calc` fails on 2038-01-19 (Oracle B): overflow"
    )
    provider.generate(
        prompt,
        system_prompt="Respond with exactly one concise sentence in plain English.",
        max_tokens=128,
        params={"kind": "impact_explanation", "entrypoint": "calc"},
        mode="mock",
        cache=cache,
    )
    replayed = explain_failure(
        "calc",
        oracle="B",
        frozen_time="2038-01-19",
        error_message="overflow",
        provider=provider,
        mode="replay",
        cache=cache,
    )
    assert replayed.endswith(".")
