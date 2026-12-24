"""Unit tests for analyzer proposals, secret scrubbing, and human approval gate."""

from __future__ import annotations

from pathlib import Path

import pytest

from expiry.analyzer import (
    AnalysisProposal,
    ApprovalRequiredError,
    approve_proposal,
    propose_analysis,
    require_approved,
)
from expiry.safety import AuditLogger
from expiry.tasks.schema import InvariantSpec


def test_propose_analysis_scrubs_secrets_and_starts_unapproved(tmp_path: Path) -> None:
    audit = AuditLogger(tmp_path / "audit.jsonl")
    code = (
        "API_KEY = 'sk-ant-secretvalue123456'\n"
        "import datetime as dt\n"
        "def due_date():\n"
        "    return dt.date.today().isoformat()\n"
    )
    proposal = propose_analysis(code, mode="mock", audit_logger=audit)

    assert isinstance(proposal, AnalysisProposal)
    assert proposal.approved is False
    assert proposal.entrypoint == "due_date"
    assert "sk-ant-secretvalue123456" not in proposal.code
    assert len(proposal.risky_dates) >= 1

    with pytest.raises(ApprovalRequiredError, match="must be approved"):
        require_approved(proposal)

    events = audit.read_all()
    assert len(events) == 1
    assert events[0].event_type == "proposal_created"


def test_approve_proposal_allows_edits_and_logs(tmp_path: Path) -> None:
    audit = AuditLogger(tmp_path / "audit.jsonl")
    proposal = propose_analysis(
        "def next_day():\n    return '2028-03-01'\n",
        mode="mock",
        audit_logger=audit,
    )
    approved = approve_proposal(
        proposal,
        approved_by="reviewer",
        invariants=[InvariantSpec(name="valid_iso_date")],
        risky_dates=["2028-02-29T12:00:00+00:00"],
        audit_logger=audit,
    )
    assert approved.approved is True
    assert approved.approved_by == "reviewer"
    assert approved.risky_dates == ["2028-02-29T12:00:00+00:00"]
    require_approved(approved)

    events = audit.read_all()
    assert [e.event_type for e in events] == ["proposal_created", "proposal_approved"]
