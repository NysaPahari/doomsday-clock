"""Grounding tests ensuring plain-language explanations only cite values from run data."""

from __future__ import annotations

from pathlib import Path

from expiry.explainer import explain_failure, is_explanation_grounded, template_explanation
from expiry.llm import DiskLLMCache, LLMProvider, LLMRequest


class _FixedTextProvider(LLMProvider):
    provider_name = "fixed"

    def __init__(self, text: str) -> None:
        super().__init__(model="fixed-explainer")
        self._text = text

    def _generate_live(self, request: LLMRequest) -> str:
        return self._text


def test_grounded_explanation_is_preserved(tmp_path: Path) -> None:
    provider = _FixedTextProvider(
        "On 2028-02-29, `add_months` fails Oracle C with 2028-03-01 instead of the expected date."
    )
    out = explain_failure(
        "add_months",
        oracle="C",
        frozen_time="2028-02-29T12:00:00+00:00",
        error_message="Expected month offset 1, got 2 (2028-03-01)",
        provider=provider,
        mode="live",
        cache=DiskLLMCache(tmp_path),
    )
    assert "2028-02-29" in out
    assert "2028-03-01" in out


def test_hallucinated_date_falls_back_to_template(tmp_path: Path) -> None:
    provider = _FixedTextProvider(
        "On 2035-07-04, `add_months` will crash and corrupt billing records."
    )
    expected_fallback = template_explanation(
        "add_months",
        oracle="C",
        frozen_time="2028-02-29T12:00:00+00:00",
        error_message="Expected 2028-02-29, got 2028-03-01",
    )
    out = explain_failure(
        "add_months",
        oracle="C",
        frozen_time="2028-02-29T12:00:00+00:00",
        error_message="Expected 2028-02-29, got 2028-03-01",
        provider=provider,
        mode="live",
        cache=DiskLLMCache(tmp_path),
    )
    assert out == expected_fallback
    assert "2035-07-04" not in out


def test_hallucinated_number_or_value_falls_back_to_template(tmp_path: Path) -> None:
    provider = _FixedTextProvider(
        "Function `add_months` returns 999 instead of 42 and drops customer renewals."
    )
    out = explain_failure(
        "add_months",
        oracle="B",
        frozen_time="2028-01-31T12:00:00+00:00",
        error_message="Expected 2028-02-29, got 2028-03-01",
        provider=provider,
        mode="live",
        cache=DiskLLMCache(tmp_path),
    )
    assert "999" not in out
    assert "42" not in out
    assert "Function `add_months` fails on 2028-01-31T12:00:00+00:00 (Oracle B)" in out


def test_hallucinated_backticked_identifier_rejected() -> None:
    assert (
        is_explanation_grounded(
            "The helper `nonexistent_fn` fails on 2028-02-29.",
            entrypoint="add_months",
            oracle="C",
            frozen_time="2028-02-29T12:00:00+00:00",
            error_message="ValueError",
        )
        is False
    )


def test_empty_explanation_falls_back_to_template(tmp_path: Path) -> None:
    provider = _FixedTextProvider("   ")
    out = explain_failure(
        "calculate_age",
        oracle="A",
        frozen_time="2028-02-29T00:00:00+00:00",
        error_message="ValueError: day is out of range for month",
        provider=provider,
        mode="live",
        cache=DiskLLMCache(tmp_path),
    )
    assert out == template_explanation(
        "calculate_age",
        oracle="A",
        frozen_time="2028-02-29T00:00:00+00:00",
        error_message="ValueError: day is out of range for month",
    )
