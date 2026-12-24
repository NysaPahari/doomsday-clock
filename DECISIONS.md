# Decisions

## Phase 1

- **JSON stdin/stdout harness protocol (no host bind-mounts):** `DockerSandboxRunner` sends the `SandboxRequest` JSON payload to `/app/harness.py` over `stdin` and reads a single JSON result line from `stdout` (while redirecting candidate `stdout`/`stderr` into `StringIO` buffers). This avoids host path translation issues across Windows/WSL2/Linux and prevents untrusted code from writing to any mounted host directory.
- **Container cleanup on timeout:** Each container is named `expiry-sandbox-<uuid>`. On `subprocess.TimeoutExpired`, `docker rm -f <name>` is invoked so timed-out containers are terminated immediately rather than lingering in the background.
- **Cross-platform `Makefile`:** Added `OS=Windows_NT` detection so `mingw32-make` works natively on Windows alongside GNU `make` on POSIX systems.
- **Time-zone application:** `harness.py` validates `tz` with `ZoneInfo(tz)`, converts aware `frozen_time` values via `.astimezone(ZoneInfo(tz))` so `time_machine.travel` applies the target local timezone to `date.today()` and `datetime.now()`, and also sets `TZ` + `time.tzset()` when available (POSIX/Docker).
- **Docker test gating:** `@pytest.mark.docker` tests skip with an explicit message if Docker is unavailable, or fail hard when `EXPIRY_REQUIRE_DOCKER=1` is set. All 11 tests (including all 3 live Docker container tests) passed against `expiry-sandbox:latest`.

## Phase 2

- **Invariant shorthand and registry:** `InvariantSpec` accepts either a string name (`non_negative`) or `{name, params}` mapping in YAML, backed by `INVARIANT_REGISTRY` in `expiry/oracles/invariants.py`.
- **Differential type+value comparison:** Oracle B compares both `return_type` and `return_value` so Python `bool`/`int` aliasing (`True == 1`) cannot pass differential checks.
- **Oracle E warnings:** Implemented via Python `ast` inspection (hardcoded years `2020..2099`, ISO date literals, `utcnow`/`utcfromtimestamp`, approximate `timedelta(days=30|365)`, and naive `now()`/`today()` mixed with aware APIs). All Oracle E findings set `is_warning=True` and `passed=True` so warnings never fail `OracleReport.passed`.
- **Validity test execution:** `tests/test_tasks_validity.py` executes both `reference_solution` and `naive_solution` via `ALLOW_UNSAFE_SUBPROCESS=1` so `make check` runs without requiring Docker, while `tests/test_sandbox.py` continues to verify Docker isolation separately.

## Housekeeping (Naming)

- **Repository and package naming:** Set distribution name to `doomsday-clock` in `pyproject.toml`, Docker sandbox image to `doomsday-clock-sandbox` across `Makefile`, `expiry/sandbox/runner.py`, and tests, while keeping the display title `Expiry Date`, tagline `the Doomsday Clock for AI-written code`, and Python import package `expiry`.
