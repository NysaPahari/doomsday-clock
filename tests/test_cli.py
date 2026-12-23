"""Smoke tests for the expiry CLI."""

from __future__ import annotations

import subprocess
import sys


def test_cli_help_exits_zero() -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "expiry", "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    assert "usage: expiry" in proc.stdout
    assert "simulated dates" in proc.stdout


def test_cli_version() -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "expiry", "--version"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    assert "0.1.0" in proc.stdout
