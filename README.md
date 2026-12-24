# Expiry Date

**The Doomsday Clock for AI-written code.** Expiry Date (`doomsday-clock`) stress-tests AI-written Python code under simulated dates and time zones, reports the earliest failing date with a minimal replayable example, proposes a fix, and retests it. Verdicts come from executing code, never from an LLM judging code.

## Current Status

Phase 1 (walking skeleton):
- `python -m expiry --help` CLI entry point
- Hardened Docker sandbox runner (`expiry/sandbox/`)
- Standalone frozen-time execution harness (`time-machine` + `zoneinfo`)
- Isolation, timeout, and frozen-time test suite

## Requirements

- Python 3.11+
- Docker (required to run untrusted code in isolation)
- `make` (or `mingw32-make` on Windows)

## Setup

```bash
make setup
make sandbox-build
```

Verify the CLI and test suite:

```bash
.venv/bin/python -m expiry --help   # Windows: .venv\Scripts\python.exe -m expiry --help
make check
```

To require the live Docker integration tests rather than skipping when Docker is unavailable:

```bash
EXPIRY_REQUIRE_DOCKER=1 make check
```

## Sandbox Hardening

Untrusted code runs inside `Dockerfile.sandbox` (`python:3.12-slim`) with:
- Non-root user (`10001:10001`)
- `--network none`
- `--read-only` root filesystem with `--tmpfs /tmp:rw,noexec,nosuid,size=64m`
- `--memory 256m`, `--cpus 0.5`, `--pids-limit 64`
- `--cap-drop ALL` and `--security-opt no-new-privileges`
- 20s default timeout with forced container removal on expiration

If Docker is unavailable, Expiry Date refuses to run untrusted code unless `ALLOW_UNSAFE_SUBPROCESS=1` is explicitly set.

## Limitations

- Python only.
- A clean result means no failure was found under the tested dates, time zones, and oracles — not a guarantee of correctness or safety.
