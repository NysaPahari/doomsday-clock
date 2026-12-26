"""Tests for `python -m expiry judge` offline verification."""

from __future__ import annotations

from expiry.judge import _step_demo_server_check


def test_judge_demo_server_check_passes() -> None:
    ok, detail = _step_demo_server_check()
    assert ok is True, detail
    assert "recorded" in detail
