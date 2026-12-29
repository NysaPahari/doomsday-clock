"""Hardened Docker sandbox runner for executing untrusted Python code."""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

from expiry.sandbox.models import DEFAULT_TIMEOUT_SECONDS, SandboxRequest, SandboxResult

logger = logging.getLogger(__name__)

DEFAULT_IMAGE = os.environ.get("EXPIRY_SANDBOX_IMAGE", "doomsday-clock-sandbox")
SANDBOX_UID_GID = "10001:10001"
MEMORY_LIMIT = "256m"
CPU_LIMIT = "0.5"
PIDS_LIMIT = "64"
TMPFS_MOUNT = "/tmp:rw,noexec,nosuid,size=64m"
UNSAFE_SUBPROCESS_ENV = "ALLOW_UNSAFE_SUBPROCESS"
MAX_CODE_BYTES = 256 * 1024
DEFAULT_MAX_CONCURRENT_SANDBOXES = int(os.environ.get("EXPIRY_MAX_SANDBOXES", "4"))


class SandboxUnavailableError(RuntimeError):
    """Raised when Docker is unavailable and unsafe subprocess execution is not enabled."""


def docker_available(timeout_seconds: float = 30.0, retries: int = 1) -> bool:
    """Return True if the Docker CLI is installed and the daemon responds.

    Retries once by default on ``subprocess.TimeoutExpired`` to absorb brief
    Docker daemon stalls during long test suites.
    """
    if shutil.which("docker") is None:
        return False
    for attempt in range(retries + 1):
        try:
            proc = subprocess.run(
                ["docker", "info", "--format", "{{.ServerVersion}}"],
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                check=False,
            )
            return proc.returncode == 0 and bool(proc.stdout.strip())
        except subprocess.TimeoutExpired:
            if attempt < retries:
                logger.warning(
                    "docker info timed out after %.1fs (attempt %d/%d); retrying once.",
                    timeout_seconds,
                    attempt + 1,
                    retries + 1,
                )
                continue
            return False
        except (OSError, subprocess.SubprocessError):
            return False
    return False


def docker_image_exists(image: str = DEFAULT_IMAGE, timeout_seconds: float = 5.0) -> bool:
    """Return True if the sandbox image exists locally."""
    if shutil.which("docker") is None:
        return False
    try:
        proc = subprocess.run(
            ["docker", "image", "inspect", image],
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return proc.returncode == 0


def build_docker_command(image: str, container_name: str) -> list[str]:
    """Construct the hardened `docker run` command matching the project brief."""
    return [
        "docker",
        "run",
        "--rm",
        "-i",
        "--name",
        container_name,
        "--user",
        SANDBOX_UID_GID,
        "--network",
        "none",
        "--read-only",
        "--tmpfs",
        TMPFS_MOUNT,
        "--memory",
        MEMORY_LIMIT,
        "--cpus",
        CPU_LIMIT,
        "--pids-limit",
        PIDS_LIMIT,
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        image,
    ]


def _force_remove_container(container_name: str) -> None:
    """Best-effort kill and remove a container that exceeded its timeout."""
    try:
        subprocess.run(
            ["docker", "rm", "-f", container_name],
            capture_output=True,
            text=True,
            timeout=5.0,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        logger.warning("Failed to force-remove timed out container %s", container_name)


def _unsafe_subprocess_allowed() -> bool:
    return os.environ.get(UNSAFE_SUBPROCESS_ENV) == "1"


def _parse_harness_output(
    raw_stdout: str,
    raw_stderr: str,
    exit_code: int | None,
    duration_ms: int,
    runner: str,
    request: SandboxRequest,
) -> SandboxResult:
    stdout_stripped = raw_stdout.strip()
    if not stdout_stripped:
        return SandboxResult(
            ok=False,
            status="error",
            error_type="SandboxError",
            error_message=f"Sandbox exited with code {exit_code} and produced no JSON output",
            stdout=raw_stdout,
            stderr=raw_stderr,
            exit_code=exit_code,
            duration_ms=duration_ms,
            runner=runner,  # type: ignore[arg-type]
            frozen_time=request.frozen_time,
            tz=request.tz,
        )

    last_line = stdout_stripped.splitlines()[-1]
    try:
        data = json.loads(last_line)
    except json.JSONDecodeError as exc:
        return SandboxResult(
            ok=False,
            status="error",
            error_type="SandboxProtocolError",
            error_message=f"Invalid JSON from harness: {exc}",
            stdout=raw_stdout,
            stderr=raw_stderr,
            exit_code=exit_code,
            duration_ms=duration_ms,
            runner=runner,  # type: ignore[arg-type]
            frozen_time=request.frozen_time,
            tz=request.tz,
        )

    return SandboxResult(
        ok=bool(data.get("ok", False)),
        status=data.get("status", "error"),
        return_value=data.get("return_value"),
        return_type=data.get("return_type"),
        error_type=data.get("error_type"),
        error_message=data.get("error_message"),
        traceback=data.get("traceback"),
        stdout=data.get("stdout", ""),
        stderr=data.get("stderr", raw_stderr),
        exit_code=exit_code,
        duration_ms=duration_ms,
        runner=runner,  # type: ignore[arg-type]
        frozen_time=request.frozen_time,
        tz=request.tz,
    )


class DockerSandboxRunner:
    """Runs Python code inside a locked-down Docker container."""

    def __init__(
        self,
        image: str = DEFAULT_IMAGE,
        default_timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        max_concurrent_sandboxes: int = DEFAULT_MAX_CONCURRENT_SANDBOXES,
    ) -> None:
        self.image = image
        self.default_timeout_seconds = default_timeout_seconds
        self.max_concurrent_sandboxes = max(1, max_concurrent_sandboxes)
        self._semaphore = threading.BoundedSemaphore(self.max_concurrent_sandboxes)
        self._counter_lock = threading.Lock()
        self._active_sandboxes = 0
        self.peak_concurrent_sandboxes = 0

    def run(self, request: SandboxRequest) -> SandboxResult:
        """Execute a `SandboxRequest` and return a structured `SandboxResult`."""
        with self._semaphore:
            with self._counter_lock:
                self._active_sandboxes += 1
                if self._active_sandboxes > self.peak_concurrent_sandboxes:
                    self.peak_concurrent_sandboxes = self._active_sandboxes
            try:
                return self._run_unlocked(request)
            finally:
                with self._counter_lock:
                    self._active_sandboxes -= 1

    def _run_unlocked(self, request: SandboxRequest) -> SandboxResult:
        if not request.code or not request.code.strip():
            return SandboxResult(
                ok=False,
                status="error",
                error_type="EmptyCodeError",
                error_message="Submitted code is empty.",
                frozen_time=request.frozen_time,
                tz=request.tz,
            )
        code_bytes = len(request.code.encode("utf-8"))
        if code_bytes > MAX_CODE_BYTES:
            return SandboxResult(
                ok=False,
                status="error",
                error_type="InputTooLargeError",
                error_message=(
                    f"Code size ({code_bytes} bytes) exceeds maximum limit of "
                    f"{MAX_CODE_BYTES} bytes."
                ),
                frozen_time=request.frozen_time,
                tz=request.tz,
            )

        payload = request.model_dump_json()
        timeout = request.timeout_seconds or self.default_timeout_seconds

        if not docker_available():
            if _unsafe_subprocess_allowed():
                logger.warning(
                    "Docker is unavailable; running untrusted code via unsafe subprocess "
                    "because %s=1 is set.",
                    UNSAFE_SUBPROCESS_ENV,
                )
                return self._run_unsafe_subprocess(request, payload, timeout)
            raise SandboxUnavailableError(
                "Docker is unavailable. Refusing to run untrusted code outside Docker. "
                f"Start Docker or explicitly set {UNSAFE_SUBPROCESS_ENV}=1 for local fallback."
            )

        if not docker_image_exists(self.image):
            raise SandboxUnavailableError(
                f"Sandbox image {self.image!r} not found. Run `make sandbox-build` first."
            )

        container_name = f"expiry-sandbox-{uuid.uuid4().hex[:12]}"
        cmd = build_docker_command(self.image, container_name)
        started = time.monotonic()

        try:
            proc = subprocess.run(
                cmd,
                input=payload,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            _force_remove_container(container_name)
            elapsed_ms = int((time.monotonic() - started) * 1000)
            stdout_text = exc.stdout if isinstance(exc.stdout, str) else ""
            stderr_text = exc.stderr if isinstance(exc.stderr, str) else ""
            return SandboxResult(
                ok=False,
                status="timeout",
                error_type="TimeoutExpired",
                error_message=f"Execution exceeded timeout of {timeout:.2f}s",
                stdout=stdout_text,
                stderr=stderr_text,
                exit_code=None,
                duration_ms=elapsed_ms,
                runner="docker",
                frozen_time=request.frozen_time,
                tz=request.tz,
            )

        elapsed_ms = int((time.monotonic() - started) * 1000)
        return _parse_harness_output(
            raw_stdout=proc.stdout,
            raw_stderr=proc.stderr,
            exit_code=proc.returncode,
            duration_ms=elapsed_ms,
            runner="docker",
            request=request,
        )

    def _run_unsafe_subprocess(
        self,
        request: SandboxRequest,
        payload: str,
        timeout: float,
    ) -> SandboxResult:
        harness_path = Path(__file__).with_name("harness.py")
        started = time.monotonic()
        try:
            proc = subprocess.run(
                [sys.executable, str(harness_path)],
                input=payload,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            elapsed_ms = int((time.monotonic() - started) * 1000)
            stdout_text = exc.stdout if isinstance(exc.stdout, str) else ""
            stderr_text = exc.stderr if isinstance(exc.stderr, str) else ""
            return SandboxResult(
                ok=False,
                status="timeout",
                error_type="TimeoutExpired",
                error_message=f"Execution exceeded timeout of {timeout:.2f}s",
                stdout=stdout_text,
                stderr=stderr_text,
                exit_code=None,
                duration_ms=elapsed_ms,
                runner="unsafe_subprocess",
                frozen_time=request.frozen_time,
                tz=request.tz,
            )

        elapsed_ms = int((time.monotonic() - started) * 1000)
        return _parse_harness_output(
            raw_stdout=proc.stdout,
            raw_stderr=proc.stderr,
            exit_code=proc.returncode,
            duration_ms=elapsed_ms,
            runner="unsafe_subprocess",
            request=request,
        )


def run_in_sandbox(
    request: SandboxRequest,
    image: str = DEFAULT_IMAGE,
) -> SandboxResult:
    """Convenience helper to run a single request with `DockerSandboxRunner`."""
    return DockerSandboxRunner(image=image).run(request)
