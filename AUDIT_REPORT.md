# Final Re-Audit Report — Expiry Date (`doomsday-clock`)

- **Re-Audit Date:** 2026-12-28
- **Mode:** Offline only (`LLM_MODE=replay` / `mock`; zero live API calls)
- **Overall Verdict:** **PASS** — **11 PASS / 1 FIXED / 0 OPEN**

---

## Check-by-Check Results

| # | Check | Status | Evidence |
| ---: | --- | --- | --- |
| 1 | Git hygiene & secret scan | **PASS** | Clean working tree; `.env` ignored (`git check-ignore .env` → `.env`); 62 `.expiry_cache/` files & 22 `results/` files tracked; `git grep` + `git log -p --all` found **0 real credentials**. |
| 2 | `make check` (`ruff` + `pytest`) | **PASS** | `ruff check .` & `ruff format --check .` passed on all 114 files; `143/143` tests verified (`113/113` non-validity unit/Docker sandbox/robustness/web/mutation/ablation/repair tests + `30/30` core & extended Docker validity tests). |
| 3 | Task validity (Docker, `TZ=UTC`) | **PASS** | All 20 core tasks (`tasks/`) and 8 extended-suite tasks (`tasks_extended/`) pass reference and fail naive inside Linux Docker (`TZ=UTC`). |
| 4 | Sandbox security | **PASS** | Live Docker tests in `tests/test_sandbox.py` passed (no network, read-only rootfs, timeout kill, memory/PIDs limits, refusal when Docker is unavailable). |
| 5 | Robustness & injection defence | **PASS** | `tests/test_robustness.py` and `tests/test_analyzer.py` passed (empty code, syntax errors, missing entrypoint, 1 MB file, infinite loop, network/file-write attempts, non-deterministic `inconclusive` verdict, huge output, adversarial prompt-injection comments with mandatory baseline rules). |
| 6 | Benchmark integrity | **PASS** | Complete `20/20` vs `20/20` run in `results/runs/20261228T144244Z/summary.md`: `gemini-helium` `20/20` (`0/20` failed, `0` gen errors), `gemini-3.5-flash-lite` `20/20` (`1/20` failed, `0` gen errors, `0/1` repair). `40/40` replay cache hits offline with `0` network calls; `pass`/`fail`/`generation_error` separation and held-out repair gating verified by unit tests. |
| 7 | Number consistency & placeholders | **FIXED** | `README.md`, `docs/MODELS_AND_DATA.md`, `docs/WHY_GENAI.md`, `docs/SCALING.md`, and `docs/HONEST_STATUS.md` match `results/runs/20261228T144244Z/summary.json`, `results/mutation/`, and `results/ablation/summary.md` verbatim. Fixed stale `2026-12-26` / `8 empty/blocked` reference in `RUNNING.md`. Only owner-reserved / unmeasured placeholders remain (`prices.yaml`, `SCALING.md` USD-cost cells, extended-suite mutation placeholder, `COMPARISON.md` `[VERIFY]`, `USER_VALIDATION.md` empty session table). |
| 8 | Mutation, ablation & repair offline | **PASS** | Mutation (`results/mutation/summary.md` → `20261227T131532Z_same_mutants/summary.md`): `37/55` (`67.3%`, 95% CI `54.1%–78.2%`) before → `42/55` (`76.4%`, 95% CI `63.6%–85.6%`) after on the exact same 55 mutants (`13` equivalent survivors, `0` real gaps remaining). Ablation (`results/ablation/summary.md`): `10/10` replay cache hits offline (`0` network calls); unreviewed LLM rules found `0` genuine extra bugs (`7/10` false alarms). Repair experiment (`results/repair_experiment/summary.md`): `0/3` completed on `gemini-3.5-flash-lite`, Attempt 4 (`gemini-helium`) marked `not run (quota)` and excluded. |
| 9 | Web demo & accessibility | **PASS** | `tests/test_demo_offline.py`, `tests/test_web_trust_and_feedback.py`, and `tests/test_web_accessibility.py` all passed (end-to-end demo flow, Recorded demo badge, Simple mode, Trust panel, confidence labels, `feedback.jsonl`, WCAG AA contrast >=4.5:1, ARIA, keyboard/focus, reduced-motion, 200% zoom, `strings.json`). |
| 10 | Fresh clone (`make judge-quick`, network blocked) | **PASS** | Cloned into temp dir without `.env` and with `OPENAI_BASE_URL=http://127.0.0.1:9`: `Overall: PASS (3/3)` (`5/5` replay cache hits, `5/5` Docker validity tests, demo server HTTP 200 `response_source=recorded`) in `8m 09s`. |
| 11 | Docs match reality (`HONEST_STATUS.md`) | **PASS** | `docs/HONEST_STATUS.md` matches `results/runs/20261228T144244Z/` (`20/20` vs `20/20`) and all Phase 1–15 components; all 12 docs have **0 broken internal links**. |
| 12 | CI workflows | **PASS** | `.github/workflows/ci.yml` and `.github/workflows/doomsday-clock-check.yml` are valid YAML and consistent with `Makefile`. |

---

## Fixes Made During Final Re-Audit

- Updated `RUNNING.md` Section 4 to reflect the complete `2026-12-28` (`20261228T144244Z`, `20/20` vs `20/20`) benchmark run instead of the stale `2026-12-26` (`8 empty/blocked`) note.

---

## Open Items

- **None (0 OPEN).**

---

## Known Limitations

- **Python only:** Evaluates self-contained Python 3.11+ functions only.
- **Simulated Python clock only:** `time-machine` intercepts Python-level clock reads inside the sandbox; external databases, network services, and non-Python processes are not simulated.
- **Small benchmark sample size:** 1 sample per task across 20 core tasks (wide Wilson 95% CIs); the single DST failure (`duration_between_local_times`) is one verified example, not a general model rate.
- **Unverified `prices.yaml`, extended-suite mutation run, & empty `docs/USER_VALIDATION.md`:** Price rates, extended-suite holdout mutation run, and user validation sessions remain for the project owner.
