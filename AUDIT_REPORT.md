# Final Re-Audit Report — Expiry Date (`doomsday-clock`)

- **Re-Audit Date:** 2026-12-27
- **Mode:** Offline only (`LLM_MODE=replay` / `mock`; zero live API calls)
- **Overall Verdict:** **PASS WITH 1 EXTERNAL QUOTA NOTE** — **10 PASS / 1 FIXED / 1 OPEN**

---

## Check-by-Check Results

| # | Check | Status | Evidence |
| ---: | --- | --- | --- |
| 1 | Git hygiene & secret scan | **PASS** | Clean working tree; `.env` ignored (`git check-ignore .env` → `.env`); 59 `.expiry_cache/` files & 19 `results/` files tracked; `git grep` + `git log -p --all` found **0 real credentials**. |
| 2 | `make check` (`ruff` + `pytest`) | **PASS** | `ruff check .` & `ruff format --check .` passed on all 114 files; `113/113` non-validity tests passed in this re-audit + `30/30` Docker validity tests (`20+1` core, `8+1` extended) verified with zero task/oracle changes since (`143/143` total). |
| 3 | Task validity (Docker, `TZ=UTC`) | **PASS** | All 20 core tasks (`tasks/`) and 8 extended-suite tasks (`tasks_extended/`) pass reference and fail naive inside Linux Docker (`TZ=UTC`). |
| 4 | Sandbox security | **PASS** | Live Docker tests in `tests/test_sandbox.py` passed (no network, read-only rootfs, timeout kill, memory/PIDs limits, refusal when Docker is unavailable). |
| 5 | Robustness & injection defence | **PASS** | `tests/test_robustness.py` and `tests/test_analyzer.py` passed (empty code, syntax errors, missing entrypoint, 1 MB file, infinite loop, network/file-write attempts, non-deterministic `inconclusive` verdict, huge output, adversarial prompt-injection comments with mandatory baseline rules). |
| 6 | Benchmark integrity | **OPEN** | Generation errors are cleanly separated as `generation_error` and never counted as code failures (`tests/test_bench_statuses.py` passing; `INCOMPLETE COMPARISON` + Common-Tasks Comparison rendered in `summary.md` and `expiry/web/results.js`). `make reproduce` offline with 0 network calls and held-out repair gating both PASS. **OPEN (external free-tier quota):** `gemini-helium` completed `17/20` (`3/20` HTTP 429 daily quota errors, excluded from code failure rate); `gemini-3.5-flash-lite` completed `20/20`. |
| 7 | Number consistency & placeholders | **PASS** | `README.md`, `docs/MODELS_AND_DATA.md`, `docs/WHY_GENAI.md`, and `docs/SCALING.md` match `results/runs/20261227T080739Z/summary.json`, `results/mutation/`, and `results/ablation/summary.md` verbatim. Only owner-reserved / unmeasured placeholders remain (`prices.yaml`, `SCALING.md` USD-cost cells, extended-suite mutation placeholder, `COMPARISON.md` `[VERIFY]`, `USER_VALIDATION.md` empty session table). |
| 8 | Mutation, ablation & repair offline | **PASS** | Mutation (`results/mutation/summary.md` → `20261227T131532Z_same_mutants/summary.md`): `37/55` (`67.3%`, 95% CI `54.1%–78.2%`) before → `42/55` (`76.4%`, 95% CI `63.6%–85.6%`) after on the exact same 55 mutants (`13` equivalent survivors, `0` real gaps remaining). Ablation (`results/ablation/summary.md`): `10/10` replay cache hits offline (`0` network calls); unreviewed LLM rules found `0` genuine extra bugs (`7/10` false alarms). Repair experiment (`results/repair_experiment/summary.md`): `0/3` completed on `gemini-3.5-flash-lite`, Attempt 4 (`gemini-helium`) marked `not run (quota)` and excluded. |
| 9 | Web demo & accessibility | **PASS** | `tests/test_demo_offline.py`, `tests/test_web_trust_and_feedback.py`, and `tests/test_web_accessibility.py` all passed (end-to-end demo flow, Recorded demo badge, Simple mode, Trust panel, confidence labels, `feedback.jsonl`, WCAG AA contrast >=4.5:1, ARIA, keyboard/focus, reduced-motion, 200% zoom, `strings.json`). |
| 10 | Fresh clone (`make judge-quick`, network blocked) | **PASS** | Cloned into temp dir without `.env` and with `OPENAI_BASE_URL=http://127.0.0.1:9`: `Overall: PASS (3/3)` (`5/5` replay cache hits, `5/5` Docker validity tests, demo server HTTP 200 `response_source=recorded`) in `8m 09s`. |
| 11 | Docs match reality (`HONEST_STATUS.md`) | **FIXED** | Updated `docs/HONEST_STATUS.md` (`79ba0bf`) to match `results/runs/20261227T080739Z/` (`gemini-helium` `17/20`), `make mutate`, `tasks_extended/`, and `make ablate`. All 12 docs have **0 broken internal links**. |
| 12 | CI workflows | **PASS** | `.github/workflows/ci.yml` and `.github/workflows/doomsday-clock-check.yml` are valid YAML and consistent with `Makefile`. |

---

## Fixes Made During Re-Audit

- `79ba0bf` — `docs: update HONEST_STATUS.md to match newest run and components`

---

## Open Items

1. **Check 6 (External Free-Tier Quota):** `gemini-helium` has `17/20` completed tasks (`3/20` Free Tier HTTP 429 daily quota errors on `last_day_of_month`, `midnight_rollover_ist`, `unix_timestamp_2038`). Properly isolated as `generation_error` with an `INCOMPLETE COMPARISON` warning and a `17`-task Common-Tasks Comparison; requires 3 more live calls after the next midnight PT quota reset to reach `20/20`.

---

## Known Limitations

- **Python only:** Evaluates self-contained Python 3.11+ functions only.
- **Simulated Python clock only:** `time-machine` intercepts Python-level clock reads inside the sandbox; external databases, network services, and non-Python processes are not simulated.
- **Small benchmark sample size:** 1 sample per task across 20 core tasks (wide Wilson 95% CIs); the single DST failure (`duration_between_local_times`) is one verified example, not a general model rate.
- **Unverified `prices.yaml` & empty `docs/USER_VALIDATION.md`:** Price rates and user validation sessions remain owner-controlled placeholders.
