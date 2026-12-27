"""Centralized LLM configuration and safe `.env` loading."""

from __future__ import annotations

import os
from pathlib import Path

DEFAULT_GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
DEFAULT_BENCH_MODELS = "gemini-helium,gemini-4-neon"
DEFAULT_HELPER_MODEL = "gemini-3.5-flash-lite"
DEFAULT_BENCH_TEMPERATURE = 1.0
DEFAULT_HELPER_TEMPERATURE = 0.0
DEFAULT_BENCH_REASONING_EFFORT = "medium"
DEFAULT_BENCH_MAX_TOKENS = 4096
DEFAULT_BENCH_JOBS = 2

_DOTENV_LOADED = False


def load_dotenv_once(path: str | Path = ".env") -> None:
    """Populate missing process env vars from `.env` without logging values."""
    global _DOTENV_LOADED
    if _DOTENV_LOADED:
        return
    _DOTENV_LOADED = True
    env_path = Path(path)
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and val and key not in os.environ:
            os.environ[key] = val


def get_helper_model() -> str:
    """Return the single configured model ID for analyzer, explainer, and fixer."""
    load_dotenv_once()
    return (
        os.environ.get("EXPIRY_HELPER_MODEL", DEFAULT_HELPER_MODEL).strip() or DEFAULT_HELPER_MODEL
    )


def get_bench_models_default() -> str:
    """Return the default comma-separated benchmark model IDs."""
    load_dotenv_once()
    return (
        os.environ.get("EXPIRY_BENCH_MODELS", DEFAULT_BENCH_MODELS).strip() or DEFAULT_BENCH_MODELS
    )


def get_bench_reasoning_effort() -> str | None:
    """Return the configured reasoning_effort for benchmark generation (default: medium)."""
    load_dotenv_once()
    raw = os.environ.get("EXPIRY_REASONING_EFFORT", DEFAULT_BENCH_REASONING_EFFORT).strip().lower()
    return raw or None
