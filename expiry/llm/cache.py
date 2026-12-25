"""Disk-backed cache for deterministic LLM calls."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

from expiry.llm.base import LLMRequest, LLMResponse

DEFAULT_CACHE_DIR = Path(".expiry_cache")


def get_cache_dir(explicit: str | Path | None = None) -> Path:
    """Return the disk cache directory from explicit path or `EXPIRY_CACHE_DIR`."""
    if explicit is not None:
        return Path(explicit)
    env_dir = os.environ.get("EXPIRY_CACHE_DIR")
    return Path(env_dir) if env_dir else DEFAULT_CACHE_DIR


def compute_cache_key(
    provider: str,
    model: str,
    prompt: str,
    params: dict[str, Any] | None = None,
) -> str:
    """Compute a stable SHA-256 cache key from `(provider, model, prompt, params)`."""
    payload = {
        "provider": provider,
        "model": model,
        "prompt": prompt,
        "params": params or {},
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def request_cache_key(request: LLMRequest) -> str:
    """Compute the cache key for an `LLMRequest` including temperature/system_prompt."""
    merged_params: dict[str, Any] = {
        "temperature": request.temperature,
        "max_tokens": request.max_tokens,
        "system_prompt": request.system_prompt,
        **({"reasoning_effort": request.reasoning_effort} if request.reasoning_effort else {}),
        **request.params,
    }
    return compute_cache_key(
        provider=request.provider,
        model=request.model,
        prompt=request.prompt,
        params=merged_params,
    )


class DiskLLMCache:
    """Content-addressed JSON cache on disk."""

    def __init__(self, cache_dir: str | Path | None = None) -> None:
        self.cache_dir = get_cache_dir(cache_dir)

    def _entry_path(self, key: str) -> Path:
        return self.cache_dir / f"{key}.json"

    def get(self, key: str) -> LLMResponse | None:
        """Load a cached `LLMResponse` if present."""
        path = self._entry_path(key)
        if not path.is_file():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        return LLMResponse.model_validate({**data, "cached": True})

    def put(self, response: LLMResponse) -> Path:
        """Persist an `LLMResponse` to disk and return its path."""
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        path = self._entry_path(response.cache_key)
        path.write_text(
            json.dumps(response.model_dump(mode="json"), indent=2, sort_keys=True),
            encoding="utf-8",
        )
        return path
