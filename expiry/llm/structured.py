"""Structured-output validation for LLM responses with one retry and safe fallback."""

from __future__ import annotations

import json
import re
from typing import Any, TypeVar

from pydantic import BaseModel, Field, ValidationError

from expiry.llm.base import LLMCacheMissError, LLMMode, LLMProvider
from expiry.llm.cache import DiskLLMCache

T = TypeVar("T", bound=BaseModel)

_JSON_BLOCK_RE = re.compile(r"\{.*\}", re.DOTALL)


class AnalyzerProposalPayload(BaseModel):
    """Validated JSON schema for LLM-proposed invariants and risky dates."""

    invariants: list[Any] = Field(default_factory=list)
    risky_dates: list[str] = Field(default_factory=list)
    args: list[Any] = Field(default_factory=list)
    kwargs: dict[str, Any] = Field(default_factory=dict)
    tz_invariant: bool = True


def extract_json_object(raw: str) -> dict[str, Any]:
    """Extract and parse a JSON object from raw LLM text, raising ValueError on failure."""
    text = raw.strip()
    if not text:
        raise ValueError("Empty LLM response.")
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        match = _JSON_BLOCK_RE.search(text)
        if not match:
            raise ValueError("No JSON object found in LLM response.") from None
        parsed = json.loads(match.group(0))
    if not isinstance(parsed, dict):
        raise ValueError("Parsed JSON payload must be an object.")
    return parsed


def generate_structured(
    provider: LLMProvider,
    prompt: str,
    schema: type[T],
    *,
    fallback: T,
    system_prompt: str | None = None,
    temperature: float = 0.0,
    max_tokens: int = 1024,
    params: dict[str, Any] | None = None,
    mode: LLMMode | None = None,
    cache: DiskLLMCache | None = None,
) -> tuple[T, bool]:
    """Call `provider.generate`, validate JSON against `schema`, retry once, then fall back.

    Returns `(validated_model, used_fallback)`. Never raises on malformed JSON or schema errors.
    """
    base_params = dict(params or {})
    first_resp = provider.generate(
        prompt,
        system_prompt=system_prompt,
        temperature=temperature,
        max_tokens=max_tokens,
        params=base_params,
        mode=mode,
        cache=cache,
    )
    try:
        data = extract_json_object(first_resp.content)
        return schema.model_validate(data), False
    except (ValueError, ValidationError) as first_err:
        retry_prompt = (
            f"{prompt}\n\n"
            "Your previous response was not valid JSON matching the required schema "
            f"({type(first_err).__name__}). Respond with ONLY a single valid JSON object "
            "and no surrounding prose or markdown."
        )
        retry_params = {**base_params, "retry": 1}
        try:
            retry_resp = provider.generate(
                retry_prompt,
                system_prompt=system_prompt,
                temperature=temperature,
                max_tokens=max_tokens,
                params=retry_params,
                mode=mode,
                cache=cache,
            )
            retry_data = extract_json_object(retry_resp.content)
            return schema.model_validate(retry_data), False
        except (ValueError, ValidationError, LLMCacheMissError):
            return fallback, True
