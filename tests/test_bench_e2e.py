"""Mock-mode end-to-end tests for `python -m expiry bench` and offline replay."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from expiry.bench import BenchSummary
from expiry.runner import EvaluationRecord


def test_bench_smoke_mock_and_replay_e2e(tmp_path: Path) -> None:
    cache_dir = tmp_path / "cache"
    mock_out = tmp_path / "run_mock"
    replay_out = tmp_path / "run_replay"

    env = {
        **os.environ,
        "ALLOW_UNSAFE_SUBPROCESS": "1",
        # Force subprocess fallback even if Docker is present for fast CI-safe mock e2e.
        "PATH": "",
    }
    # Preserve system Python dir on PATH if needed, though sys.executable is absolute.
    mock_proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "expiry",
            "bench",
            "--models",
            "mock:alpha",
            "--smoke",
            "--mode",
            "mock",
            "--out-dir",
            str(mock_out),
            "--cache-dir",
            str(cache_dir),
        ],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert mock_proc.returncode == 0, mock_proc.stderr
    assert "Benchmark complete:" in mock_proc.stdout

    raw_lines = (mock_out / "raw.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(raw_lines) == 2
    mock_records = [EvaluationRecord.model_validate_json(line) for line in raw_lines]
    assert all(r.mode == "mock" and r.cached is False for r in mock_records)

    summary = BenchSummary.model_validate_json((mock_out / "summary.json").read_text("utf-8"))
    assert "alpha" in summary.models
    assert summary.models["alpha"].total_runs == 2
    assert "95% Wilson CI" in (mock_out / "summary.md").read_text("utf-8")

    # Replay from disk cache with no network / mock generation.
    replay_proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "expiry",
            "bench",
            "--models",
            "mock:alpha",
            "--smoke",
            "--mode",
            "replay",
            "--out-dir",
            str(replay_out),
            "--cache-dir",
            str(cache_dir),
        ],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert replay_proc.returncode == 0, replay_proc.stderr
    replay_lines = (replay_out / "raw.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(replay_lines) == 2
    replay_records = [EvaluationRecord.model_validate_json(line) for line in replay_lines]
    assert all(r.cached is True for r in replay_records)
    assert (
        json.loads((replay_out / "summary.json").read_text("utf-8"))["models"]["alpha"][
            "total_runs"
        ]
        == 2
    )
