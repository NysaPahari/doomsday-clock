"""Plain-language one-sentence impact explanation for verified date/timezone failures."""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

from expiry.llm import (
    DEFAULT_HELPER_TEMPERATURE,
    DiskLLMCache,
    LLMMode,
    LLMProvider,
    MockLLMProvider,
    build_provider,
    get_helper_model,
    get_llm_mode,
)
from expiry.safety import scrub_secrets

_ISO_DATE_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}(?:T[0-9:+.-]+)?\b")
_NUMBER_RE = re.compile(r"\b\d+(?:\.\d+)?\b")
_BACKTICK_RE = re.compile(r"`([^`]+)`")


def _first_sentence(text: str) -> str:
    collapsed = " ".join(text.strip().split())
    if not collapsed:
        return ""
    for sep in (". ", "! ", "? "):
        if sep in collapsed:
            return collapsed.split(sep, 1)[0].rstrip(".!?") + "."
    return collapsed if collapsed.endswith((".", "!", "?")) else f"{collapsed}."


def template_explanation(
    entrypoint: str,
    *,
    oracle: str | None = None,
    frozen_time: str | None = None,
    error_message: str | None = None,
) -> str:
    """Return a deterministic grounded template sentence using only run data."""
    clean_entry = scrub_secrets(entrypoint)
    clean_msg = scrub_secrets(error_message or "unexpected behavior")
    when = f"on {frozen_time}" if frozen_time else "under simulated date/timezone conditions"
    which = f" (Oracle {oracle})" if oracle else ""
    return (
        f"Function `{clean_entry}` fails {when}{which} due to {clean_msg}, "
        "which can cause incorrect calculations or service disruptions on that date."
    )


def _allowed_tokens(
    entrypoint: str,
    *,
    oracle: str | None = None,
    frozen_time: str | None = None,
    error_message: str | None = None,
    allowed_values: Iterable[Any] | None = None,
) -> tuple[str, set[str]]:
    parts: list[str] = [entrypoint]
    if oracle:
        parts.append(str(oracle))
    if frozen_time:
        parts.append(str(frozen_time))
    if error_message:
        parts.append(str(error_message))
    if allowed_values is not None:
        for val in allowed_values:
            if val is not None:
                parts.append(str(val))
    corpus = "\n".join(parts)

    numbers: set[str] = set(_NUMBER_RE.findall(corpus))
    for num in list(numbers):
        # Allow stripped leading zeros (e.g. "01" -> "1") for date components
        if num.isdigit():
            numbers.add(str(int(num)))
    return corpus, numbers


def is_explanation_grounded(
    text: str,
    *,
    entrypoint: str,
    oracle: str | None = None,
    frozen_time: str | None = None,
    error_message: str | None = None,
    allowed_values: Iterable[Any] | None = None,
) -> bool:
    """Return True iff every date, number, and backticked value in `text` appears in run data."""
    cleaned = text.strip()
    if not cleaned:
        return False

    corpus, allowed_numbers = _allowed_tokens(
        entrypoint,
        oracle=oracle,
        frozen_time=frozen_time,
        error_message=error_message,
        allowed_values=allowed_values,
    )

    for iso_match in _ISO_DATE_RE.findall(cleaned):
        if "T" in iso_match:
            if iso_match not in corpus:
                return False
        elif iso_match not in corpus:
            return False

    for num in _NUMBER_RE.findall(cleaned):
        normalized = str(int(num)) if num.isdigit() else num
        if num not in allowed_numbers and normalized not in allowed_numbers:
            return False

    for literal in _BACKTICK_RE.findall(cleaned):
        if literal not in corpus:
            return False

    return True


def explain_failure(
    entrypoint: str,
    *,
    oracle: str | None = None,
    frozen_time: str | None = None,
    error_message: str | None = None,
    allowed_values: Iterable[Any] | None = None,
    provider: LLMProvider | None = None,
    mode: LLMMode | None = None,
    cache: DiskLLMCache | None = None,
) -> str:
    """Return a single-sentence plain-language impact summary grounded in run data."""
    clean_entry = scrub_secrets(entrypoint)
    clean_msg = scrub_secrets(error_message or "unexpected behavior")
    resolved_mode = get_llm_mode(mode)

    fallback = template_explanation(
        clean_entry,
        oracle=oracle,
        frozen_time=frozen_time,
        error_message=clean_msg,
    )

    if resolved_mode == "mock":
        return fallback

    if provider is not None:
        llm = provider
    elif resolved_mode == "mock":
        llm = MockLLMProvider(model="mock-explainer")
    else:
        llm = build_provider(get_helper_model())
    prompt = (
        f"In ONE plain-language sentence, explain the real-world user/business impact when "
        f"Python function `{clean_entry}` fails on {frozen_time or 'a future date'} "
        f"(Oracle {oracle or 'unknown'}): {clean_msg}"
    )
    resp = llm.generate(
        prompt,
        system_prompt="Respond with exactly one concise sentence in plain English.",
        temperature=DEFAULT_HELPER_TEMPERATURE,
        max_tokens=128,
        params={"kind": "impact_explanation", "entrypoint": clean_entry},
        mode=resolved_mode,
        cache=cache,
    )
    candidate = _first_sentence(resp.content)
    if not is_explanation_grounded(
        candidate,
        entrypoint=clean_entry,
        oracle=oracle,
        frozen_time=frozen_time,
        error_message=clean_msg,
        allowed_values=allowed_values,
    ):
        return fallback
    return candidate
