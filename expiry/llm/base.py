"""Base interfaces, request/response models, and mode handling for LLM providers."""

from __future__ import annotations

import os
import time
from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Any, Literal

from pydantic import BaseModel, Field

from expiry.llm.scrubber import scrub_secrets

if TYPE_CHECKING:
    from expiry.llm.cache import DiskLLMCache
    from expiry.safety.audit import AuditLogger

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
    reasoning_effort: str | None = None
    params: dict[str, Any] = Field(default_factory=dict)


class LLMResponse(BaseModel):
    """Normalized LLM generation response."""

    provider: str
    model: str
    content: str
    cache_key: str
    cached: bool = False
    mode: LLMMode = "live"
    blocked_or_empty: bool = False
    finish_reason: str | None = None
    usage: dict[str, Any] | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    latency_ms: int | None = None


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

    def _generate_mock(self, request: LLMRequest) -> str:
        """Return a deterministic offline completion when `LLM_MODE=mock`."""
        entrypoint = request.params.get("entrypoint") or "solution"
        return (
            "import datetime as dt\n"
            f"def {entrypoint}(*args, **kwargs):\n"
            "    return dt.date.today().isoformat()\n"
        )

    def generate(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        temperature: float = 0.0,
        max_tokens: int = 1024,
        reasoning_effort: str | None = None,
        params: dict[str, Any] | None = None,
        mode: LLMMode | None = None,
        cache: DiskLLMCache | None = None,
        audit_logger: AuditLogger | None = None,
    ) -> LLMResponse:
        """Generate a completion with secret scrubbing, temperature control, and disk caching."""
        from expiry.llm.cache import DiskLLMCache, request_cache_key
        from expiry.llm.config import load_dotenv_once
        from expiry.safety.audit import AuditLogger as _AuditLogger

        load_dotenv_once()
        resolved_mode = get_llm_mode(mode)
        disk_cache = cache or DiskLLMCache()
        logger = audit_logger
        if logger is None and os.environ.get("EXPIRY_AUDIT_LOG"):
            logger = _AuditLogger()

        def _audit(resp: LLMResponse, call_latency_ms: int | None) -> None:
            if logger is None:
                return
            logger.record(
                "llm_call",
                actor=resp.provider,
                details={
                    "model": resp.model,
                    "input_tokens": resp.input_tokens,
                    "output_tokens": resp.output_tokens,
                    "latency_ms": call_latency_ms,
                    "cache_hit": resp.cached,
                    "mode": resp.mode,
                    "cache_key": resp.cache_key,
                },
            )

        clean_prompt = scrub_secrets(prompt)
        clean_system = scrub_secrets(system_prompt) if system_prompt is not None else None

        request = LLMRequest(
            provider=self.provider_name,
            model=self.model,
            prompt=clean_prompt,
            system_prompt=clean_system,
            temperature=temperature,
            max_tokens=max_tokens,
            reasoning_effort=reasoning_effort,
            params=params or {},
        )
        cache_key = request_cache_key(request)

        t_cache = time.monotonic()
        cached = disk_cache.get(cache_key)
        if cached is not None:
            hit_latency_ms = int((time.monotonic() - t_cache) * 1000)
            _audit(cached, hit_latency_ms)
            return cached

        if resolved_mode == "replay":
            raise LLMCacheMissError(
                f"{self.provider_name}:{self.model} (key={cache_key}) "
                "not in cache; run with LLM_MODE=live and your own key"
            )

        if resolved_mode == "mock":
            started_mock = time.monotonic()
            content = self._generate_mock(request)
            mock_latency_ms = int((time.monotonic() - started_mock) * 1000)
            response = LLMResponse(
                provider=self.provider_name,
                model=self.model,
                content=content,
                cache_key=cache_key,
                cached=False,
                mode="mock",
                blocked_or_empty=not bool(content.strip()),
                input_tokens=0,
                output_tokens=0,
                latency_ms=mock_latency_ms,
            )
            disk_cache.put(response)
            _audit(response, mock_latency_ms)
            return response

        started = time.monotonic()
        content = self._generate_live(request)
        latency_ms = int((time.monotonic() - started) * 1000)
        finish_reason = getattr(self, "_last_finish_reason", None)
        usage = getattr(self, "_last_usage", None)
        in_tok = None
        out_tok = None
        if isinstance(usage, dict):
            in_tok = usage.get("prompt_tokens")
            if in_tok is None:
                in_tok = usage.get("input_tokens")
            out_tok = usage.get("completion_tokens")
            if out_tok is None:
                out_tok = usage.get("output_tokens")
        is_empty = not bool(content.strip()) or finish_reason in {"content_filter", "safety"}
        response = LLMResponse(
            provider=self.provider_name,
            model=self.model,
            content=content,
            cache_key=cache_key,
            cached=False,
            mode="live",
            blocked_or_empty=is_empty,
            finish_reason=finish_reason,
            usage=usage,
            input_tokens=int(in_tok) if in_tok is not None else None,
            output_tokens=int(out_tok) if out_tok is not None else None,
            latency_ms=latency_ms,
        )
        disk_cache.put(response)
        _audit(response, latency_ms)
        return response
