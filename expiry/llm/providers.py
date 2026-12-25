"""Anthropic, OpenAI-compatible, and mock LLM provider implementations."""

from __future__ import annotations

import os
from typing import Any

import httpx

from expiry.llm.base import LLMConfigurationError, LLMProvider, LLMRequest

DEFAULT_ANTHROPIC_BASE_URL = "https://api.anthropic.com/v1"
DEFAULT_OPENAI_BASE_URL = "https://api.openai.com/v1"
DEFAULT_TIMEOUT_SECONDS = 60.0


class AnthropicProvider(LLMProvider):
    """LLM provider backed by Anthropic's Messages API."""

    provider_name = "anthropic"

    def __init__(
        self,
        model: str | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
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

    def _require_api_key(self) -> str:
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

        resp = httpx.post(
            f"{self.base_url}/messages",
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json=body,
            timeout=self.timeout_seconds,
        )
        resp.raise_for_status()
        data = resp.json()
        blocks = data.get("content", [])
        text_parts = [b.get("text", "") for b in blocks if b.get("type") == "text"]
        return "\n".join(part for part in text_parts if part).strip()


class OpenAICompatibleProvider(LLMProvider):
    """LLM provider backed by an OpenAI-compatible `/chat/completions` API."""

    provider_name = "openai"

    def __init__(
        self,
        model: str | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        resolved_model = model or os.environ.get("OPENAI_MODEL", "")
        if not resolved_model:
            raise LLMConfigurationError(
                "OpenAI-compatible model not configured; set OPENAI_MODEL or pass model explicitly."
            )
        super().__init__(model=resolved_model)
        self._explicit_api_key = api_key
        self.base_url = (
            base_url or os.environ.get("OPENAI_BASE_URL") or DEFAULT_OPENAI_BASE_URL
        ).rstrip("/")
        self.timeout_seconds = timeout_seconds

    def _require_api_key(self) -> str:
        key = self._explicit_api_key or os.environ.get("OPENAI_API_KEY", "")
        if not key:
            raise LLMConfigurationError(
                "Missing OPENAI_API_KEY environment variable for live OpenAI-compatible call."
            )
        return key

    def _generate_live(self, request: LLMRequest) -> str:
        api_key = self._require_api_key()
        messages: list[dict[str, str]] = []
        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt})
        messages.append({"role": "user", "content": request.prompt})

        resp = httpx.post(
            f"{self.base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": request.model,
                "messages": messages,
                "temperature": request.temperature,
                "max_tokens": request.max_tokens,
            },
            timeout=self.timeout_seconds,
        )
        resp.raise_for_status()
        data = resp.json()
        choices = data.get("choices", [])
        if not choices:
            return ""
        return str(choices[0].get("message", {}).get("content", "")).strip()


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
    elif spec.lower() in {"anthropic", "openai", "mock"}:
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
    if provider_key == "openai":
        return OpenAICompatibleProvider(model=model_name or None)
    if provider_key == "mock":
        return MockLLMProvider(model=model_name or "mock-default")
    raise LLMConfigurationError(f"Unknown provider prefix {provider_key!r} in {model_spec!r}")
