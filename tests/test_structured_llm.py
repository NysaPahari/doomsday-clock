"""Tests for Pydantic structured-output validation with one retry and baseline fallback."""

from __future__ import annotations

import json
from pathlib import Path

from expiry.analyzer import BASELINE_RULES, DEFAULT_RISKY_DATES, propose_analysis
from expiry.llm import (
    AnalyzerProposalPayload,
    DiskLLMCache,
    LLMProvider,
    LLMRequest,
    generate_structured,
)


class _SequenceProvider(LLMProvider):
    provider_name = "seq"

    def __init__(self, responses: list[str]) -> None:
        super().__init__(model="seq-test")
        self._responses = list(responses)
        self.calls = 0

    def _generate_live(self, request: LLMRequest) -> str:
        idx = min(self.calls, len(self._responses) - 1)
        self.calls += 1
        return self._responses[idx]


def test_structured_valid_on_first_attempt(tmp_path: Path) -> None:
    provider = _SequenceProvider(
        [
            json.dumps(
                {
                    "invariants": ["valid_iso_date"],
                    "risky_dates": ["2028-02-29T12:00:00+00:00"],
                    "args": ["2028-01-31", 1],
                    "kwargs": {},
                    "tz_invariant": True,
                }
            )
        ]
    )
    fallback = AnalyzerProposalPayload(risky_dates=list(DEFAULT_RISKY_DATES))
    payload, used_fallback = generate_structured(
        provider,
        "propose",
        AnalyzerProposalPayload,
        fallback=fallback,
        mode="live",
        cache=DiskLLMCache(tmp_path),
    )
    assert used_fallback is False
    assert provider.calls == 1
    assert payload.invariants == ["valid_iso_date"]
    assert payload.risky_dates == ["2028-02-29T12:00:00+00:00"]


def test_structured_retries_once_on_invalid_json(tmp_path: Path) -> None:
    provider = _SequenceProvider(
        [
            "not json at all!!!",
            json.dumps(
                {
                    "invariants": ["non_negative"],
                    "risky_dates": ["2038-01-19T03:14:07+00:00"],
                    "args": [],
                    "kwargs": {},
                    "tz_invariant": True,
                }
            ),
        ]
    )
    fallback = AnalyzerProposalPayload(risky_dates=list(DEFAULT_RISKY_DATES))
    payload, used_fallback = generate_structured(
        provider,
        "propose",
        AnalyzerProposalPayload,
        fallback=fallback,
        mode="live",
        cache=DiskLLMCache(tmp_path),
    )
    assert used_fallback is False
    assert provider.calls == 2
    assert payload.invariants == ["non_negative"]


def test_structured_retries_once_on_schema_error_and_falls_back(tmp_path: Path) -> None:
    provider = _SequenceProvider(
        [
            json.dumps({"invariants": "not-a-list", "risky_dates": 123}),
            "still broken json {{{",
        ]
    )
    fallback = AnalyzerProposalPayload(risky_dates=["2028-02-29T00:00:00+00:00"])
    payload, used_fallback = generate_structured(
        provider,
        "propose",
        AnalyzerProposalPayload,
        fallback=fallback,
        mode="live",
        cache=DiskLLMCache(tmp_path),
    )
    assert used_fallback is True
    assert provider.calls == 2
    assert payload == fallback


def test_analyzer_falls_back_to_baseline_on_malformed_llm_output(tmp_path: Path) -> None:
    provider = _SequenceProvider(["garbage 1", "garbage 2"])
    proposal = propose_analysis(
        "def f():\n    return 1\n",
        entrypoint="f",
        provider=provider,
        mode="live",
        cache=DiskLLMCache(tmp_path),
    )
    assert provider.calls == 2
    assert proposal.risky_dates == DEFAULT_RISKY_DATES
    assert proposal.baseline_rules == list(BASELINE_RULES)
    assert proposal.tz_invariant is True
