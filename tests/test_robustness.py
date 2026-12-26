"""Robustness tests proving safe failure on adversarial or malformed inputs."""

from __future__ import annotations

import pytest

from expiry.oracles import run_oracles
from expiry.sandbox import (
    DEFAULT_IMAGE,
    DockerSandboxRunner,
    SandboxRequest,
    docker_available,
    docker_image_exists,
)
from expiry.sandbox.harness import MAX_OUTPUT_CHARS
from expiry.tasks.schema import TaskCase, TaskSpec


def _subprocess_runner(monkeypatch: pytest.MonkeyPatch) -> DockerSandboxRunner:
    monkeypatch.setattr("expiry.sandbox.runner.docker_available", lambda: False)
    monkeypatch.setenv("ALLOW_UNSAFE_SUBPROCESS", "1")
    return DockerSandboxRunner()


def test_empty_code_fails_safely(monkeypatch: pytest.MonkeyPatch) -> None:
    runner = _subprocess_runner(monkeypatch)
    res = runner.run(SandboxRequest(code="   \n\t  ", func_name="f"))
    assert res.ok is False
    assert res.status == "error"
    assert res.error_type == "EmptyCodeError"


def test_syntax_error_fails_safely(monkeypatch: pytest.MonkeyPatch) -> None:
    runner = _subprocess_runner(monkeypatch)
    res = runner.run(SandboxRequest(code="def broken(:\n    return 1\n", func_name="broken"))
    assert res.ok is False
    assert res.status == "error"
    assert res.error_type == "SyntaxError"


def test_missing_entrypoint_fails_safely(monkeypatch: pytest.MonkeyPatch) -> None:
    runner = _subprocess_runner(monkeypatch)
    res = runner.run(SandboxRequest(code="def other():\n    return 1\n", func_name="expected_fn"))
    assert res.ok is False
    assert res.status == "error"
    assert res.error_type == "AttributeError"
    assert "expected_fn" in (res.error_message or "")


def test_one_megabyte_file_rejected_safely(monkeypatch: pytest.MonkeyPatch) -> None:
    runner = _subprocess_runner(monkeypatch)
    huge_code = "# " + ("A" * (1024 * 1024)) + "\ndef f(): return 1\n"
    res = runner.run(SandboxRequest(code=huge_code, func_name="f"))
    assert res.ok is False
    assert res.status == "error"
    assert res.error_type == "InputTooLargeError"


def test_infinite_loop_killed_at_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    runner = _subprocess_runner(monkeypatch)
    res = runner.run(
        SandboxRequest(
            code="def spin():\n    while True:\n        pass\n",
            func_name="spin",
            timeout_seconds=1.0,
        )
    )
    assert res.ok is False
    assert res.status == "timeout"
    assert res.error_type == "TimeoutExpired"


def test_huge_stdout_truncated_safely(monkeypatch: pytest.MonkeyPatch) -> None:
    runner = _subprocess_runner(monkeypatch)
    res = runner.run(
        SandboxRequest(
            code="def noisy():\n    print('X' * 500_000)\n    return 42\n",
            func_name="noisy",
            timeout_seconds=5.0,
        )
    )
    assert res.ok is True
    assert res.return_value == 42
    assert len(res.stdout) <= MAX_OUTPUT_CHARS + 64
    assert "[output truncated]" in res.stdout


def test_nondeterministic_code_returns_inconclusive_verdict(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runner = _subprocess_runner(monkeypatch)
    task = TaskSpec(
        id="nondet_test",
        title="Determinism Check",
        prompt="Return a constant integer.",
        entrypoint="roll",
        reference_solution="def roll():\n    return 1\n",
        naive_solution="def roll():\n    return 2\n",
        tz_invariant=False,
        cases=[TaskCase(name="c1", frozen_time="2028-02-29T12:00:00+00:00", tz="UTC")],
    )
    nondet_code = "import random\ndef roll():\n    return random.randint(1, 10**9)\n"
    report = run_oracles(task, nondet_code, runner=runner)
    assert report.passed is False
    assert report.verdict == "inconclusive"
    assert report.earliest_failure is not None
    assert "NonDeterministicError" in report.earliest_failure.message


@pytest.mark.docker
def test_docker_blocks_network_and_file_writes() -> None:
    if not docker_available() or not docker_image_exists(DEFAULT_IMAGE):
        pytest.skip("Docker daemon or sandbox image unavailable")

    runner = DockerSandboxRunner()
    net_res = runner.run(
        SandboxRequest(
            code=(
                "import socket\n"
                "def try_net():\n"
                "    socket.create_connection(('1.1.1.1', 53), timeout=2)\n"
                "    return 'connected'\n"
            ),
            func_name="try_net",
            timeout_seconds=10.0,
        )
    )
    assert net_res.ok is False
    assert net_res.status in {"error", "timeout"}

    fs_res = runner.run(
        SandboxRequest(
            code=(
                "def try_write():\n"
                "    with open('/app/bad.txt', 'w') as f:\n"
                "        f.write('nope')\n"
                "    return 'written'\n"
            ),
            func_name="try_write",
            timeout_seconds=10.0,
        )
    )
    assert fs_res.ok is False
    assert fs_res.status == "error"
