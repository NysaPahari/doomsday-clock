"""Unit tests for the append-only JSONL audit log."""

from __future__ import annotations

from pathlib import Path

from expiry.safety import AuditLogger


def test_audit_logger_appends_jsonl_without_overwriting(tmp_path: Path) -> None:
    log_path = tmp_path / "audit.jsonl"
    logger = AuditLogger(log_path)

    assert logger.read_all() == []

    e1 = logger.record("proposal_created", actor="analyzer", details={"proposal_id": "p1"})
    e2 = logger.record("proposal_approved", actor="human", details={"proposal_id": "p1"})

    # A fresh logger instance on the same file must append, not overwrite.
    logger2 = AuditLogger(log_path)
    e3 = logger2.record("scan_executed", actor="runner", details={"passed": True})

    events = logger2.read_all()
    assert [e.event_type for e in events] == [
        "proposal_created",
        "proposal_approved",
        "scan_executed",
    ]
    assert events[0].timestamp == e1.timestamp
    assert events[1].actor == e2.actor == "human"
    assert events[2].details == e3.details == {"passed": True}
