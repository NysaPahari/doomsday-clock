"""Append-only JSONL audit log for Expiry Date safety and governance events."""

from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

DEFAULT_AUDIT_LOG_PATH = Path("results") / "audit.jsonl"


def get_audit_log_path(explicit: str | Path | None = None) -> Path:
    """Resolve the audit log path from explicit argument or `EXPIRY_AUDIT_LOG`."""
    if explicit is not None:
        return Path(explicit)
    env_path = os.environ.get("EXPIRY_AUDIT_LOG")
    return Path(env_path) if env_path else DEFAULT_AUDIT_LOG_PATH


class AuditEvent(BaseModel):
    """Single immutable audit log entry."""

    timestamp: str
    event_type: str
    actor: str = "system"
    details: dict[str, Any] = Field(default_factory=dict)


class AuditLogger:
    """Append-only JSONL audit logger."""

    def __init__(self, log_path: str | Path | None = None) -> None:
        self.log_path = get_audit_log_path(log_path)

    def record(
        self,
        event_type: str,
        *,
        actor: str = "system",
        details: dict[str, Any] | None = None,
    ) -> AuditEvent:
        """Append a single audit event as a JSON line."""
        event = AuditEvent(
            timestamp=dt.datetime.now(dt.UTC).isoformat(),
            event_type=event_type,
            actor=actor,
            details=details or {},
        )
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with self.log_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(event.model_dump(mode="json"), sort_keys=True) + "\n")
        return event

    def read_all(self) -> list[AuditEvent]:
        """Read all recorded audit events in chronological append order."""
        if not self.log_path.is_file():
            return []
        return [
            AuditEvent.model_validate_json(line)
            for line in self.log_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
