"""Tests proving quota/generation-error repair attempts are marked `not run (quota)`."""

from __future__ import annotations

from expiry.fixer import summarize_repair_attempts


def test_quota_and_generation_errors_marked_not_run_and_excluded_from_rate() -> None:
    raw_attempts = [
        {
            "attempt": 1,
            "model": "gemini-3.5-flash-lite",
            "status": "fail",
            "passed_original": False,
            "passed_held_out": False,
            "repair_succeeded": False,
        },
        {
            "attempt": 2,
            "model": "gemini-3.5-flash-lite",
            "status": "pass",
            "passed_original": True,
            "passed_held_out": True,
            "repair_succeeded": True,
        },
        {
            "attempt": 3,
            "model": "gemini-helium",
            "status": "http_429",
            "passed_original": False,
            "passed_held_out": False,
            "repair_succeeded": False,
        },
        {
            "attempt": 4,
            "model": "gemini-helium",
            "status": "generation_error",
            "passed_original": False,
            "passed_held_out": False,
            "repair_succeeded": False,
        },
    ]

    result = summarize_repair_attempts(raw_attempts)
    # Rows are preserved (never deleted)
    assert len(result["attempts"]) == 4
    # Only the 2 completed attempts count in the denominator (1/2 = 0.5, NOT 1/4 = 0.25)
    assert result["completed_attempts"] == 2
    assert result["succeeded_attempts"] == 1
    assert result["not_run_quota_attempts"] == 2
    assert result["success_rate"] == 0.5

    row3, row4 = result["attempts"][2], result["attempts"][3]
    assert row3["status"] == "not run (quota)"
    assert row3["repair_succeeded"] is None
    assert row4["status"] == "not run (quota)"
    assert row4["repair_succeeded"] is None
