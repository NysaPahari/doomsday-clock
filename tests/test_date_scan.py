"""Tests for single-process earliest-failure daily scan (2027-01-01 to 2040-12-31)."""

from __future__ import annotations

from pathlib import Path

import pytest

from expiry.analyzer import ApprovalRequiredError, approve_proposal, propose_analysis
from expiry.runner import scan_earliest_failure
from expiry.safety import AuditLogger
from expiry.tasks.schema import InvariantSpec


def test_scan_requires_approved_proposal() -> None:
    proposal = propose_analysis("def f():\n    return 1\n", mode="mock")
    with pytest.raises(ApprovalRequiredError):
        scan_earliest_failure(proposal.code, proposal.entrypoint, proposal=proposal)


def test_scan_finds_earliest_failing_date_in_single_process(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr("expiry.sandbox.runner.docker_available", lambda: False)
    monkeypatch.setenv("ALLOW_UNSAFE_SUBPROCESS", "1")

    code = (
        "import datetime as dt\n"
        "def check_epoch():\n"
        "    now = dt.datetime.now(dt.timezone.utc)\n"
        "    if now.date() >= dt.date(2038, 1, 19):\n"
        "        return -1\n"
        "    return 1\n"
    )
    audit = AuditLogger(tmp_path / "audit.jsonl")
    proposal = approve_proposal(
        propose_analysis(code, mode="mock", audit_logger=audit),
        invariants=[InvariantSpec(name="positive")],
        audit_logger=audit,
    )

    result = scan_earliest_failure(
        proposal.code,
        proposal.entrypoint,
        invariants=proposal.invariants,
        proposal=proposal,
        audit_logger=audit,
    )
    assert result.passed is False
    assert result.failed_oracle == "C"
    assert result.earliest_failing_date is not None
    assert result.earliest_failing_date.startswith("2038-01-19")
    assert result.dates_checked > 4000


def test_scan_clean_function_checks_full_2027_to_2040_range(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("expiry.sandbox.runner.docker_available", lambda: False)
    monkeypatch.setenv("ALLOW_UNSAFE_SUBPROCESS", "1")

    code = "import datetime as dt\ndef ok():\n    return dt.date.today().isoformat()\n"
    result = scan_earliest_failure(
        code,
        "ok",
        invariants=[InvariantSpec(name="valid_iso_date")],
    )
    assert result.passed is True
    assert result.earliest_failing_date is None
    # 2027-01-01 through 2040-12-31 inclusive is 5,114 days.
    assert result.dates_checked == 5114
