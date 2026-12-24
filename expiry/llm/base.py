"""Base interfaces, request/response models, and mode handling for LLM providers."""

from __future__ import annotations

import os
from abc import ABC, abstractmethod
from typing import Any, Literal

from pydantic import BaseModel, Field

LLMMode = Literal["live", "replay", "mock"]


class LLMConfigurationError(RuntimeError):
    """Raised when required provider env vars or configuration are missing."""


class LLMCacheMissError(RuntimeError):
    """Raised in `replay` mode when no cached response exists for the request."""


class LLMRequest(BaseModel):
    """Normalized LLM generation request."""

    provider: str
    model: str
    prompt: str
    system_prompt: str | None = None
    temperature: float = 0.0
    max_tokens: int = 1024
    params: dict[str, Any] = Field(default_factory=dict)


class LLMResponse(BaseModel):
    """Normalized LLM generation response."""

    provider: str
    model: str
    content: str
    cache_key: str
    cached: bool = False
    mode: LLMMode = "live"


def get_llm_mode(explicit: str | None = None) -> LLMMode:
    """Resolve `LLM_MODE` from explicit argument or environment (default: `mock`)."""
    raw = (explicit or os.environ.get("LLM_MODE") or "mock").strip().lower()
    if raw not in {"live", "replay", "mock"}:
        raise LLMConfigurationError(f"Invalid LLM_MODE {raw!r}; expected live, replay, or mock")
    return raw  # type: ignore[return-value]


class LLMProvider(ABC):
    """Abstract interface implemented by all LLM providers."""

    provider_name: str

    def __init__(self, model: str) -> None:
        self.model = model

    @abstractmethod
    def _generate_live(self, request: LLMRequest) -> str:
        """Invoke the live remote API and return the raw text completion."""
