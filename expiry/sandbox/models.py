"""Data models for sandbox execution requests and results."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

DEFAULT_TIMEOUT_SECONDS = 20.0


class SandboxRequest(BaseModel):
    """Input payload sent to the sandbox harness."""

    code: str
    func_name: str
    args: list[Any] = Field(default_factory=list)
    kwargs: dict[str, Any] = Field(default_factory=dict)
    frozen_time: str | None = None
    tz: str = "UTC"
    timeout_seconds: float = Field(default=DEFAULT_TIMEOUT_SECONDS, gt=0)


class SandboxResult(BaseModel):
    """Structured JSON outcome returned from executing code in the sandbox."""

    ok: bool
    status: Literal["ok", "error", "timeout"]
    return_value: Any = None
    return_type: str | None = None
    error_type: str | None = None
    error_message: str | None = None
    traceback: str | None = None
    stdout: str = ""
    stderr: str = ""
    exit_code: int | None = None
    duration_ms: int = 0
    runner: Literal["docker", "unsafe_subprocess"] = "docker"
    frozen_time: str | None = None
    tz: str | None = None
