"""Tests for the hardened Docker sandbox runner and frozen-time harness."""

from __future__ import annotations

import errno
import os
import time

import pytest

from expiry.sandbox import (
    DEFAULT_IMAGE,
    DockerSandboxRunner,
    SandboxRequest,
    SandboxUnavailableError,
    build_docker_command,
    docker_available,
    docker_image_exists,
)
from expiry.sandbox.harness import execute_payload


def test_build_docker_command_enforces_hardened_flags() -> None:
    cmd = build_docker_command(image="doomsday-clock-sandbox", container_name="expiry-test-1")
    joined = " ".join(cmd)

    assert "--rm" in cmd
    assert "--user 10001:10001" in joined
    assert "--network none" in joined
    assert "--read-only" in cmd
    assert any(part.startswith("/tmp") for part in cmd)
    assert "--tmpfs" in cmd
    assert "--memory 256m" in joined
    assert "--cpus 0.5" in joined
    assert "--pids-limit 64" in joined
    assert "--cap-drop ALL" in joined
    assert "--security-opt no-new-privileges" in joined
    assert cmd[-1] == "doomsday-clock-sandbox"


def test_docker_available_retries_once_on_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import subprocess

    calls: list[float] = []

    def fake_run(cmd, *, capture_output, text, timeout, check):  # type: ignore[no-untyped-def]
        calls.append(timeout)
        if len(calls) == 1:
            raise subprocess.TimeoutExpired(cmd=cmd, timeout=timeout)
        return subprocess.CompletedProcess(cmd, 0, stdout="29.10.2\n", stderr="")

    monkeypatch.setattr("expiry.sandbox.runner.shutil.which", lambda _: "docker")
    monkeypatch.setattr("expiry.sandbox.runner.subprocess.run", fake_run)

    assert docker_available() is True
    assert len(calls) == 2
    assert all(t >= 30.0 for t in calls)


def test_docker_available_returns_false_after_retry_timeouts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import subprocess

    calls = 0

    def fake_run(cmd, *, capture_output, text, timeout, check):  # type: ignore[no-untyped-def]
        nonlocal calls
        calls += 1
        raise subprocess.TimeoutExpired(cmd=cmd, timeout=timeout)

    monkeypatch.setattr("expiry.sandbox.runner.shutil.which", lambda _: "docker")
    monkeypatch.setattr("expiry.sandbox.runner.subprocess.run", fake_run)

    assert docker_available() is False
    assert calls == 2


def test_refuses_when_docker_unavailable_without_opt_in(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("expiry.sandbox.runner.docker_available", lambda: False)
    monkeypatch.delenv("ALLOW_UNSAFE_SUBPROCESS", raising=False)

    runner = DockerSandboxRunner()
    req = SandboxRequest(code="def f(): return 1", func_name="f")

    with pytest.raises(SandboxUnavailableError, match="ALLOW_UNSAFE_SUBPROCESS=1"):
        runner.run(req)


def test_allows_unsafe_subprocess_when_explicitly_opted_in(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("expiry.sandbox.runner.docker_available", lambda: False)
    monkeypatch.setenv("ALLOW_UNSAFE_SUBPROCESS", "1")

    runner = DockerSandboxRunner()
    req = SandboxRequest(
        code=(
            "import datetime as dt\n"
            "def today_iso():\n"
            "    print('noisy output')\n"
            "    return dt.date.today().isoformat()\n"
        ),
        func_name="today_iso",
        frozen_time="2028-02-29T12:00:00+00:00",
        tz="UTC",
    )
    result = runner.run(req)

    assert result.ok is True
    assert result.status == "ok"
    assert result.runner == "unsafe_subprocess"
    assert result.return_value == "2028-02-29"
    assert result.return_type == "str"
    assert result.stdout == "noisy output\n"


def test_unsafe_subprocess_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("expiry.sandbox.runner.docker_available", lambda: False)
    monkeypatch.setenv("ALLOW_UNSAFE_SUBPROCESS", "1")

    runner = DockerSandboxRunner()
    req = SandboxRequest(
        code="def spin():\n    while True:\n        pass\n",
        func_name="spin",
        timeout_seconds=1.0,
    )
    started = time.monotonic()
    result = runner.run(req)
    elapsed = time.monotonic() - started

    assert result.ok is False
    assert result.status == "timeout"
    assert result.error_type == "TimeoutExpired"
    assert elapsed < 5.0


def test_harness_captures_exceptions_and_stdout() -> None:
    output = execute_payload(
        {
            "code": ("def boom(x):\n    print('before crash')\n    raise ValueError(f'bad {x}')\n"),
            "func_name": "boom",
            "args": [42],
            "frozen_time": "2030-01-01T00:00:00+00:00",
            "tz": "UTC",
        }
    )
    assert output["ok"] is False
    assert output["status"] == "error"
    assert output["error_type"] == "ValueError"
    assert output["error_message"] == "bad 42"
    assert output["stdout"] == "before crash\n"
    assert "ValueError: bad 42" in output["traceback"]


def test_harness_frozen_time_utc_and_ist() -> None:
    output = execute_payload(
        {
            "code": (
                "import datetime as dt\n"
                "from zoneinfo import ZoneInfo\n"
                "def snapshot():\n"
                "    now_utc = dt.datetime.now(dt.timezone.utc)\n"
                "    now_ist = now_utc.astimezone(ZoneInfo('Asia/Kolkata'))\n"
                "    return {\n"
                "        'utc_iso': now_utc.isoformat(),\n"
                "        'ist_iso': now_ist.isoformat(),\n"
                "        'ist_date': now_ist.date().isoformat(),\n"
                "    }\n"
            ),
            "func_name": "snapshot",
            "frozen_time": "2028-02-29T23:30:00+00:00",
            "tz": "Asia/Kolkata",
        }
    )
    assert output["ok"] is True, output["error_message"]
    assert output["return_value"]["utc_iso"].startswith("2028-02-29T23:30:00")
    assert output["return_value"]["ist_iso"].startswith("2028-03-01T05:00:00")
    assert output["return_value"]["ist_date"] == "2028-03-01"


def _require_docker() -> None:
    require = os.environ.get("EXPIRY_REQUIRE_DOCKER") == "1"
    if not docker_available():
        msg = "Docker daemon is unavailable; start Docker to run sandbox isolation tests."
        if require:
            pytest.fail(msg)
        pytest.skip(msg)
    if not docker_image_exists(DEFAULT_IMAGE):
        msg = f"Docker image {DEFAULT_IMAGE!r} is missing; run `make sandbox-build` first."
        if require:
            pytest.fail(msg)
        pytest.skip(msg)


@pytest.mark.docker
def test_docker_no_network_and_read_only_filesystem() -> None:
    _require_docker()
    runner = DockerSandboxRunner()
    req = SandboxRequest(
        code=(
            "import errno\n"
            "import os\n"
            "import socket\n"
            "def probe():\n"
            "    uid = os.getuid()\n"
            "    try:\n"
            "        sock = socket.create_connection(('1.1.1.1', 53), timeout=2)\n"
            "        sock.close()\n"
            "        net_blocked = False\n"
            "        net_error = None\n"
            "    except OSError as exc:\n"
            "        net_blocked = True\n"
            "        net_error = f'{type(exc).__name__}:{exc.errno}'\n"
            "\n"
            "    root_ro_errno = None\n"
            "    try:\n"
            "        with open('/app/escape.txt', 'w', encoding='utf-8') as f:\n"
            "            f.write('nope')\n"
            "        root_writable = True\n"
            "    except OSError as exc:\n"
            "        root_writable = False\n"
            "        root_ro_errno = exc.errno\n"
            "\n"
            "    with open('/tmp/allowed.txt', 'w', encoding='utf-8') as f:\n"
            "        f.write('ok')\n"
            "    with open('/tmp/allowed.txt', 'r', encoding='utf-8') as f:\n"
            "        tmp_contents = f.read()\n"
            "\n"
            "    return {\n"
            "        'uid': uid,\n"
            "        'net_blocked': net_blocked,\n"
            "        'net_error': net_error,\n"
            "        'root_writable': root_writable,\n"
            "        'root_ro_errno': root_ro_errno,\n"
            "        'tmp_contents': tmp_contents,\n"
            "    }\n"
        ),
        func_name="probe",
        timeout_seconds=10.0,
    )
    result = runner.run(req)

    assert result.ok is True, result.error_message
    assert result.runner == "docker"
    data = result.return_value
    assert data["uid"] == 10001
    assert data["net_blocked"] is True
    assert data["root_writable"] is False
    assert data["root_ro_errno"] in (errno.EROFS, errno.EACCES)
    assert data["tmp_contents"] == "ok"


@pytest.mark.docker
def test_docker_infinite_loop_killed_at_timeout() -> None:
    _require_docker()
    runner = DockerSandboxRunner()
    req = SandboxRequest(
        code="def spin():\n    while True:\n        pass\n",
        func_name="spin",
        timeout_seconds=2.0,
    )
    started = time.monotonic()
    result = runner.run(req)
    elapsed = time.monotonic() - started

    assert result.ok is False
    assert result.status == "timeout"
    assert result.runner == "docker"
    assert result.error_type == "TimeoutExpired"
    assert elapsed < 10.0


@pytest.mark.docker
def test_docker_frozen_time_takes_effect() -> None:
    _require_docker()
    runner = DockerSandboxRunner()
    code = (
        "import datetime as dt\n"
        "def snapshot():\n"
        "    print('inside container')\n"
        "    return {\n"
        "        'today': dt.date.today().isoformat(),\n"
        "        'local_now': dt.datetime.now().isoformat(),\n"
        "        'utc_now': dt.datetime.now(dt.timezone.utc).isoformat(),\n"
        "    }\n"
    )

    utc_result = runner.run(
        SandboxRequest(
            code=code,
            func_name="snapshot",
            frozen_time="2028-02-29T23:30:00+00:00",
            tz="UTC",
            timeout_seconds=10.0,
        )
    )
    assert utc_result.ok is True, utc_result.error_message
    assert utc_result.runner == "docker"
    assert utc_result.return_value["today"] == "2028-02-29"
    assert utc_result.return_value["utc_now"].startswith("2028-02-29T23:30:00")
    assert utc_result.return_value["local_now"].startswith("2028-02-29T23:30:00")
    assert utc_result.stdout == "inside container\n"

    ist_result = runner.run(
        SandboxRequest(
            code=code,
            func_name="snapshot",
            frozen_time="2028-02-29T23:30:00+00:00",
            tz="Asia/Kolkata",
            timeout_seconds=10.0,
        )
    )
    assert ist_result.ok is True, ist_result.error_message
    assert ist_result.return_value["today"] == "2028-03-01"
    assert ist_result.return_value["local_now"].startswith("2028-03-01T05:00:00")
    assert ist_result.return_value["utc_now"].startswith("2028-02-29T23:30:00")
