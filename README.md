# Expiry Date

The Doomsday Clock for AI-written code: it time-travels your code through leap days, month-ends and time zones to find the day it breaks, then helps fix it.

Verdicts come from executing Python code inside a sandbox, never from an LLM judging code.

> **New here?** See **[RUNNING.md](RUNNING.md)** for full Windows/macOS/Linux setup, verified offline commands (`make judge-quick` / `make reproduce`), the offline web demo (`make demo`), live API key instructions, and troubleshooting — or read **[docs/PROJECT_TOUR.md](docs/PROJECT_TOUR.md)** for a 1-page map of the entire repository.

## What the Doomsday Clock Shows

The countdown header summarizes the execution verdict across the simulated 2027–2040 scan window:

- **When a failure is found:** it displays the earliest failing date, how many daily dates were checked before the first break, and the failing oracle (paired with both an icon and text label).
- **When no failure is found:** it displays a clean status badge and the total number of dates checked. A clean countdown means no failure was observed under the tested dates, time zones, and invariants — not a guarantee of safety.

## What It Does

- **Oracles A–E:**
  - **Oracle A:** crashes, timeouts (20s default), or wrong return types.
  - **Oracle B:** differential comparison against a hand-written reference solution at the same frozen timestamp and time zone.
  - **Oracle C:** named invariants (`non_negative`, `positive`, `valid_iso_date`, `tz_aware_iso_datetime`, `same_or_earlier_dom`, `exact_month_offset`, etc.).
  - **Oracle D:** metamorphic time-zone invariance across `UTC`, `Asia/Kolkata`, `America/Los_Angeles`, and `Pacific/Kiritimati`.
  - **Oracle E:** static AST warnings for stale assumptions (hardcoded years, `utcnow`, naive/aware mixing, 30/365-day approximations). Warnings are informational and never fail a run.
- **20 Self-Authored Benchmark Tasks (`tasks/`):** covering leap days (`2028-02-29`), non-leap centuries (`2100-02-28`), year-ends, US DST transitions, IST midnight/fiscal-year rollovers, and Year-2038 (`2038-01-19`).
- **Single-Process Daily Scan:** scans every day from `2027-01-01` through `2040-12-31` (5,114 days) inside one sandbox process to find the earliest failing date.
- **Minimal Replayable Failures & Fixer:** shrinks failing inputs, saves replay reports (`python -m expiry replay <report_id> <case_id>`), generates one-sentence plain-language impact summaries, proposes fixes without leaking reference solutions, and retests on held-out dates.
- **Safeguards:** secret scrubber before any text reaches a model, mandatory human approval for rules and fixes, append-only JSONL audit log, and a locked-down Docker sandbox.

## Quick Start

### Requirements

- Python 3.11+
- Docker (required to run untrusted code in isolation)
- `make` (or `mingw32-make` on Windows)

### Setup

```bash
git clone https://github.com/NysaPahari/doomsday-clock.git
cd doomsday-clock
make setup
make sandbox-build
make check
```

### Offline Demo (`make demo`)

Run the web UI completely offline with pre-recorded cache responses (`demo_cache/`) and the built-in buggy `add_months` example:

```bash
make demo
```

Then open `http://127.0.0.1:8000` (Analyzer) and `http://127.0.0.1:8000/results` (Benchmark Results).

> On machines without Docker running, you can opt in to local subprocess fallback for development only with `ALLOW_UNSAFE_SUBPROCESS=1`. Never use this with untrusted code.

## For Judges

You can verify Expiry Date completely offline (no API key or network needed) or run a live check with your own key:

```bash
# 1. One-command offline check (reproduces benchmark + validity tests + demo health)
python -m expiry judge     # or: make judge

# 2. Launch the offline reproducible web demo (pre-recorded demo_cache/)
python -m expiry serve --mode replay --cache-dir demo_cache   # or: make demo

# 3. Optional: run a one-sample live check with your own API key in .env
LLM_MODE=live python -m expiry bench --models gemini-3.5-flash-lite --samples 1 --tasks all --repair --jobs 1
```

Live runs use the reader's own API key, and provider free-tier rate or daily limits may apply. See [RUNNING.md](RUNNING.md) for step-by-step setup on Windows, macOS, and Linux.

## Benchmarking & Reproducibility

Copy `.env.example` to `.env` and configure your provider keys and model IDs (`ANTHROPIC_API_KEY` / `ANTHROPIC_MODEL`, `OPENAI_API_KEY` / `OPENAI_MODEL`, `LLM_MODE=live`).

```bash
# Cheap live-key smoke check (2 tasks x 1 sample)
python -m expiry bench --models anthropic,openai --smoke --mode live

# Full benchmark run (writes results/runs/<timestamp>/raw.jsonl, summary.json, summary.md)
make bench BENCH_MODELS="anthropic,openai" BENCH_SAMPLES=3 BENCH_TASKS=all

# Reproduce results offline from the disk cache (zero network calls)
make reproduce BENCH_MODELS="anthropic,openai" BENCH_SAMPLES=3 BENCH_TASKS=all

# Run AST mutation testing against the 20 core task reference solutions (no API keys needed)
make mutate
```

> **Extended suite (`tasks_extended/`):** 8 additional realistic tasks (anchored 31st reminders, last Friday, ISO week-year boundaries, DST-fold ambiguity, Feb 29 age, business days with holidays, Indian fiscal quarters, and meeting invite TZ conversion) are kept strictly separate from the core 20-task benchmark (`--tasks-dir tasks_extended`).
>
> **Mutation testing (`make mutate`, 20 core tasks, date `2026-12-27`):** Before adding gap-closing cases: `37/55` killed, `18` survived (`67.3%`, 95% Wilson CI `54.1%–78.2%`, `results/mutation/summary.md`). After adding cases for the 5 real gaps on the exact same 55 mutants: `42/55` killed, `13` survived (`76.4%`, 95% Wilson CI `63.6%–85.6%`, `results/mutation/20261227T131532Z_same_mutants/summary.md`). Extended-suite mutation testing: `[RESULTS PENDING: run make mutate --tasks-dir tasks_extended]`.
>
> **Independent holdout mutation (`results/mutation_holdout/summary.md`, date `2026-12-29`):** `15/16` killed (`93.8%`, 95% Wilson CI `71.7%–98.9%`), with the 16-mutant manifest frozen in commit `dd2bdcd` (`mutants_holdout/MANIFEST.md`) before running. One survivor (`H05`, `indian_fiscal_year` starting in March) exposed a missing mid-March case, fixed afterwards in commit `0ffdbfe`, recorded as post-hoc in `results/mutation_holdout/posthoc_H05.md`, and **not** part of the independent score. Note: these mutants were written by the same AI tool that built the oracles, so a human-written set would be a stronger test.

### Latest Benchmark Results

Measured run `20261228T144244Z` (date: `2026-12-28`, models: `gemini-helium`, `gemini-3.5-flash-lite`, **20 tasks × 1 sample**, reproduced offline via `LLM_MODE=replay python -m expiry bench --models gemini-helium,gemini-3.5-flash-lite --samples 1 --tasks all --repair --jobs 2 --mode replay`):

- **Scope & honesty note:** Sample size is small (**1 sample per task across 20 tasks**), so **95% Wilson confidence intervals are wide**. These generations were collected on the **free tier**. The observed failure rate on everyday date tasks was low, and the single DST failure (`duration_between_local_times` on `2028-03-12T08:00:00+00:00`) is **one verified example, not a general model rate**.

| Model | Completed / Total | Failure Rate (95% Wilson CI) | Generation Errors | Oracle A | Oracle B | Oracle C | Oracle D | Warnings (E) | Median Earliest Failing Date | Repair Success (95% Wilson CI) |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `gemini-helium` | 20/20 | 0/20 0.0% (0.0%–16.1%) | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) | 0 | `—` | — |
| `gemini-3.5-flash-lite` | 20/20 | 1/20 5.0% (0.9%–23.6%) | 0 (0.0%) | 0 (0.0%) | 1 (5.0%) | 0 (0.0%) | 0 (0.0%) | 0 | `2028-03-12T08:00:00+00:00` | 0/1 0.0% (0.0%–79.3%) |

## Sandbox Hardening

Untrusted code runs inside `Dockerfile.sandbox` (`python:3.12-slim`, image `doomsday-clock-sandbox`) with:

- Non-root user (`10001:10001`)
- `--network none`
- `--read-only` root filesystem with `--tmpfs /tmp:rw,noexec,nosuid,size=64m`
- `--memory 256m`, `--cpus 0.5`, `--pids-limit 64`
- `--cap-drop ALL` and `--security-opt no-new-privileges`
- 20s default timeout with forced container removal on expiration

If Docker is unavailable, Expiry Date refuses to run untrusted code unless `ALLOW_UNSAFE_SUBPROCESS=1` is explicitly set.

## Documentation

- [Project Tour](docs/PROJECT_TOUR.md)
- [Running & Reproduction Guide](RUNNING.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Honest Component Status](docs/HONEST_STATUS.md)
- [Responsible AI & Safeguards](docs/RESPONSIBLE_AI.md)
- [Models, Libraries & Data](docs/MODELS_AND_DATA.md)
- [License (MIT)](LICENSE)

## Limitations

- **Python only.** Expiry Date evaluates Python 3.11+ functions only.
- **Only Python-level clock reads are simulated.** `time-machine` intercepts Python/C-level `datetime` and `time` calls inside the sandbox process; external system clocks, native libraries that bypass Python clock hooks, database server clocks, and remote network timestamps are not simulated.
- **A clean result is not a guarantee.** Passing all tested dates, time zones, inputs, and oracles means no failure was found under those specific checks — it is not a proof of correctness or production safety.
- **Timezone shifting on Windows fallback:** `time.tzset()` is POSIX-only; full local time-zone shifting for naive `datetime.now()`/`date.today()` calls requires the Linux Docker sandbox.
