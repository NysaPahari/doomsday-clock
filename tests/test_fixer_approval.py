"""Tests enforcing the fixer approval gate and audit logging."""

from __future__ import annotations

from pathlib import Path

import pytest

from expiry.fixer import FixApprovalRequiredError, FixProposal, apply_fix, approve_fix
from expiry.oracles import OracleReport
from expiry.safety import AuditLogger


def _sample_fix_proposal() -> FixProposal:
    return FixProposal(
        proposal_id="fix-123",
        task_id="trial_expiry",
        original_code="def f(): return 1",
        proposed_code="def f(): return 2",
        original_report=OracleReport(task_id="trial_expiry", passed=True),
        held_out_report=OracleReport(task_id="trial_expiry__held_out", passed=True),
        passed_original=True,
        passed_held_out=True,
        repair_succeeded=True,
        approved=False,
    )


def test_unapproved_fix_is_never_applied(tmp_path: Path) -> None:
    target = tmp_path / "candidate.py"
    target.write_text("ORIGINAL", encoding="utf-8")
    audit = AuditLogger(tmp_path / "audit.jsonl")
    proposal = _sample_fix_proposal()

    with pytest.raises(FixApprovalRequiredError, match="must be approved"):
        apply_fix(proposal, target_path=target, audit_logger=audit)

    assert target.read_text(encoding="utf-8") == "ORIGINAL"
    assert audit.read_all() == []


def test_approved_fix_writes_target_and_logs_audit(tmp_path: Path) -> None:
    target = tmp_path / "candidate.py"
    audit = AuditLogger(tmp_path / "audit.jsonl")
    proposal = _sample_fix_proposal()

    approved = approve_fix(proposal, approved_by="alice", audit_logger=audit)
    assert approved.approved is True
    assert approved.approved_by == "alice"
    assert approved.approved_at is not None

    written = apply_fix(approved, target_path=target, audit_logger=audit)
    assert written == "def f(): return 2"
    assert target.read_text(encoding="utf-8") == "def f(): return 2"

    events = audit.read_all()
    assert [e.event_type for e in events] == ["fix_approved", "fix_applied"]
    assert events[0].actor == "alice"
    assert events[1].details["proposal_id"] == "fix-123"
