# Decisions

## Phase 1

- **JSON stdin/stdout harness protocol (no host bind-mounts):** `DockerSandboxRunner` sends the `SandboxRequest` JSON payload to `/app/harness.py` over `stdin` and reads a single JSON result line from `stdout` (while redirecting candidate `stdout`/`stderr` into `StringIO` buffers). This avoids host path translation issues across Windows/WSL2/Linux and prevents untrusted code from writing to any mounted host directory.
- **Container cleanup on timeout:** Each container is named `expiry-sandbox-<uuid>`. On `subprocess.TimeoutExpired`, `docker rm -f <name>` is invoked so timed-out containers are terminated immediately rather than lingering in the background.
- **Cross-platform `Makefile`:** Added `OS=Windows_NT` detection so `mingw32-make` works natively on Windows alongside GNU `make` on POSIX systems.
- **Time-zone application:** `harness.py` validates `tz` with `ZoneInfo(tz)`, converts aware `frozen_time` values via `.astimezone(ZoneInfo(tz))` so `time_machine.travel` applies the target local timezone to `date.today()` and `datetime.now()`, and also sets `TZ` + `time.tzset()` when available (POSIX/Docker).
- **Docker test gating:** `@pytest.mark.docker` tests skip with an explicit message if Docker is unavailable, or fail hard when `EXPIRY_REQUIRE_DOCKER=1` is set. All 11 tests (including all 3 live Docker container tests) passed against `expiry-sandbox:latest`.
