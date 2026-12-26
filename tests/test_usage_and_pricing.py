"""Tests for per-call LLM usage metadata, audit logging, and prices.yaml."""

from __future__ import annotations

import json
from pathlib import Path

from expiry.llm import (
    DiskLLMCache,
    LLMProvider,
    LLMRequest,
    ModelPrice,
    PriceTable,
    estimate_cost_usd,
    load_price_table,
)
from expiry.safety import AuditLogger


class _MeteredProvider(LLMProvider):
    provider_name = "metered"

    def __init__(self) -> None:
        super().__init__(model="test-metered-model")

    def _generate_live(self, request: LLMRequest) -> str:
        self._last_usage = {"prompt_tokens": 120, "completion_tokens": 45}
        self._last_finish_reason = "stop"
        return "def solution():\n    return 1\n"


def test_usage_recorded_in_cache_metadata_and_audit_log(tmp_path: Path) -> None:
    cache = DiskLLMCache(tmp_path / "cache")
    audit = AuditLogger(tmp_path / "audit.jsonl")
    provider = _MeteredProvider()

    # 1. Cache miss (live)
    first = provider.generate("hello", mode="live", cache=cache, audit_logger=audit)
    assert first.cached is False
    assert first.model == "test-metered-model"
    assert first.input_tokens == 120
    assert first.output_tokens == 45
    assert first.latency_ms is not None and first.latency_ms >= 0

    # Verify stored on disk in cache metadata
    cached_file = tmp_path / "cache" / f"{first.cache_key}.json"
    stored = json.loads(cached_file.read_text(encoding="utf-8"))
    assert stored["model"] == "test-metered-model"
    assert stored["input_tokens"] == 120
    assert stored["output_tokens"] == 45
    assert "latency_ms" in stored

    # 2. Cache hit
    second = provider.generate("hello", mode="live", cache=cache, audit_logger=audit)
    assert second.cached is True
    assert second.input_tokens == 120
    assert second.output_tokens == 45

    events = audit.read_all()
    assert len(events) == 2
    assert events[0].event_type == "llm_call"
    assert events[0].details["cache_hit"] is False
    assert events[0].details["model"] == "test-metered-model"
    assert events[0].details["input_tokens"] == 120
    assert events[0].details["output_tokens"] == 45
    assert events[0].details["latency_ms"] is not None

    assert events[1].event_type == "llm_call"
    assert events[1].details["cache_hit"] is True
    assert events[1].details["input_tokens"] == 120
    assert events[1].details["output_tokens"] == 45


def test_default_prices_yaml_has_unverified_placeholders() -> None:
    table = load_price_table("prices.yaml")
    assert "verify before use" in table.notice.lower()
    assert len(table.models) >= 1
    for entry in table.models.values():
        assert entry.verified is False
        assert entry.input_per_1m_usd is None
        assert entry.output_per_1m_usd is None
    assert estimate_cost_usd("gemini-2.5-flash", 1000, 500, price_table=table) is None


def test_estimate_cost_usd_with_configured_prices() -> None:
    table = PriceTable(
        models={
            "custom-model": ModelPrice(
                input_per_1m_usd=2.0,
                output_per_1m_usd=8.0,
                verified=True,
                note="user-verified",
            )
        }
    )
    # 500k input @ $2/1M = $1.00; 250k output @ $8/1M = $2.00 => $3.00
    assert estimate_cost_usd("custom-model", 500_000, 250_000, price_table=table) == 3.0
    assert estimate_cost_usd("unknown-model", 1000, 1000, price_table=table) is None
