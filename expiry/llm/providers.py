"""Anthropic, OpenAI-compatible (including Gemini), and mock LLM provider implementations."""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from typing import Any

import httpx

from expiry.llm.base import LLMConfigurationError, LLMProvider, LLMRequest
from expiry.llm.config import DEFAULT_GEMINI_BASE_URL, load_dotenv_once

DEFAULT_ANTHROPIC_BASE_URL = "https://api.anthropic.com/v1"
DEFAULT_OPENAI_BASE_URL = "https://api.openai.com/v1"
DEFAULT_TIMEOUT_SECONDS = 90.0
DEFAULT_MAX_RETRIES = 4
DEFAULT_BACKOFF_BASE_SECONDS = 1.0


class AnthropicProvider(LLMProvider):
    """LLM provider backed by Anthropic's Messages API."""

    provider_name = "anthropic"

    def __init__(
        self,
        model: str | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        max_retries: int = DEFAULT_MAX_RETRIES,
        backoff_base_seconds: float = DEFAULT_BACKOFF_BASE_SECONDS,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        load_dotenv_once()
        resolved_model = model or os.environ.get("ANTHROPIC_MODEL", "")
        if not resolved_model:
            raise LLMConfigurationError(
                "Anthropic model not configured; set ANTHROPIC_MODEL or pass model explicitly."
            )
        super().__init__(model=resolved_model)
        self._explicit_api_key = api_key
        self.base_url = (
            base_url or os.environ.get("ANTHROPIC_BASE_URL") or DEFAULT_ANTHROPIC_BASE_URL
        ).rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.backoff_base_seconds = backoff_base_seconds
        self._sleep = sleep_fn

    def _require_api_key(self) -> str:
        load_dotenv_once()
        key = self._explicit_api_key or os.environ.get("ANTHROPIC_API_KEY", "")
        if not key:
            raise LLMConfigurationError(
                "Missing ANTHROPIC_API_KEY environment variable for live Anthropic call."
            )
        return key

    def _generate_live(self, request: LLMRequest) -> str:
        api_key = self._require_api_key()
        body: dict[str, Any] = {
            "model": request.model,
            "max_tokens": request.max_tokens,
            "temperature": request.temperature,
            "messages": [{"role": "user", "content": request.prompt}],
        }
        if request.system_prompt:
            body["system"] = request.system_prompt

        headers = {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        resp: httpx.Response | None = None
        for attempt in range(self.max_retries + 1):
            resp = httpx.post(
                f"{self.base_url}/messages",
                headers=headers,
                json=body,
                timeout=self.timeout_seconds,
            )
            if resp.status_code in {429, 500, 502, 503, 504} and attempt < self.max_retries:
                retry_after = resp.headers.get("Retry-After")
                if retry_after and retry_after.replace(".", "", 1).isdigit():
                    delay = float(retry_after)
                else:
                    delay = self.backoff_base_seconds * (2**attempt)
                self._sleep(delay)
                continue
            break
        assert resp is not None
        resp.raise_for_status()
        data = resp.json()
        self._last_finish_reason = data.get("stop_reason")
        self._last_usage = data.get("usage")
        blocks = data.get("content", [])
        text_parts = [b.get("text", "") for b in blocks if b.get("type") == "text"]
        return "\n".join(part for part in text_parts if part).strip()


class OpenAICompatibleProvider(LLMProvider):
    """LLM provider backed by an OpenAI-compatible `/chat/completions` API (including Gemini)."""

    provider_name = "openai"

    def __init__(
        self,
        model: str | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        max_retries: int = DEFAULT_MAX_RETRIES,
        backoff_base_seconds: float = DEFAULT_BACKOFF_BASE_SECONDS,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        load_dotenv_once()
        resolved_model = model or os.environ.get("OPENAI_MODEL", "")
        if not resolved_model:
            raise LLMConfigurationError(
                "OpenAI-compatible model not configured; set OPENAI_MODEL or pass model explicitly."
            )
        super().__init__(model=resolved_model)
        self._explicit_api_key = api_key
        default_url = (
            DEFAULT_GEMINI_BASE_URL
            if resolved_model.lower().startswith("gemini")
            else DEFAULT_OPENAI_BASE_URL
        )
        self.base_url = (base_url or os.environ.get("OPENAI_BASE_URL") or default_url).rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.backoff_base_seconds = backoff_base_seconds
        self._sleep = sleep_fn

    def _require_api_key(self) -> str:
        load_dotenv_once()
        key = (
            self._explicit_api_key
            or os.environ.get("OPENAI_API_KEY", "")
            or os.environ.get("GEMINI_API_KEY", "")
        )
        if not key:
            raise LLMConfigurationError(
                "Missing OPENAI_API_KEY (or GEMINI_API_KEY) environment variable for live API call."
            )
        return key

    def _compute_retry_delay(self, resp: httpx.Response, attempt: int) -> float:
        retry_after = resp.headers.get("Retry-After")
        if retry_after:
            try:
                return max(0.0, float(retry_after))
            except ValueError:
                pass
        return self.backoff_base_seconds * (2**attempt)

    def _generate_live(self, request: LLMRequest) -> str:
        api_key = self._require_api_key()
        messages: list[dict[str, str]] = []
        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt})
        messages.append({"role": "user", "content": request.prompt})

        payload: dict[str, Any] = {
            "model": request.model,
            "messages": messages,
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
        }
        if request.reasoning_effort:
            payload["reasoning_effort"] = request.reasoning_effort

        resp: httpx.Response | None = None
        for attempt in range(self.max_retries + 1):
            try:
                resp = httpx.post(
                    f"{self.base_url}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                    timeout=self.timeout_seconds,
                )
            except (httpx.ReadTimeout, httpx.ConnectTimeout, httpx.RemoteProtocolError):
                if attempt < self.max_retries:
                    self._sleep(self.backoff_base_seconds * (2**attempt))
                    continue
                raise
            if resp.status_code in {429, 503} and attempt < self.max_retries:
                self._sleep(self._compute_retry_delay(resp, attempt))
                continue
            resp.raise_for_status()
            break

        assert resp is not None
        data = resp.json()
        self._last_usage = data.get("usage")
        choices = data.get("choices") or []
        if not choices:
            self._last_finish_reason = "empty"
            return ""
        choice = choices[0] or {}
        self._last_finish_reason = choice.get("finish_reason")
        if self._last_finish_reason in {"content_filter", "safety"}:
            return ""
        message = choice.get("message") or {}
        content = message.get("content")
        if not content:
            return ""
        return str(content).strip()


class MockLLMProvider(LLMProvider):
    """Offline mock provider for tests and deterministic local runs."""

    provider_name = "mock"

    def __init__(self, model: str = "mock-default") -> None:
        super().__init__(model=model)

    def _generate_live(self, request: LLMRequest) -> str:
        return self._generate_mock(request)


def build_provider(model_spec: str) -> LLMProvider:
    """Construct an `LLMProvider` from `<provider>:<model>` or `<provider>` alias."""
    spec = model_spec.strip()
    if not spec:
        raise LLMConfigurationError("Model specification must not be empty")

    if ":" in spec:
        prefix, model_name = spec.split(":", 1)
        provider_key = prefix.strip().lower()
        model_name = model_name.strip()
    elif spec.lower() in {"anthropic", "openai", "gemini", "mock"}:
        provider_key = spec.lower()
        model_name = ""
    elif spec.lower().startswith("claude"):
        provider_key = "anthropic"
        model_name = spec
    elif spec.lower().startswith("mock"):
        provider_key = "mock"
        model_name = spec
    else:
        provider_key = "openai"
        model_name = spec

    if provider_key == "anthropic":
        return AnthropicProvider(model=model_name or None)
    if provider_key in {"openai", "gemini"}:
        base_url = DEFAULT_GEMINI_BASE_URL if provider_key == "gemini" else None
        return OpenAICompatibleProvider(model=model_name or None, base_url=base_url)
    if provider_key == "mock":
        return MockLLMProvider(model=model_name or "mock-default")
    raise LLMConfigurationError(f"Unknown provider prefix {provider_key!r} in {model_spec!r}")
