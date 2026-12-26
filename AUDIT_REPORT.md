# Final Audit Report — Expiry Date (`doomsday-clock`)

- **Audit Date:** 2026-12-26
- **Mode:** Offline only (`LLM_MODE=replay` / `mock`; zero live API calls)
- **Overall Verdict:** **CONDITIONAL PASS (3 OPEN items requiring owner decision)** — **6 PASS / 3 FIXED / 3 OPEN**

---

## Check-by-Check Results

| # | Check | Status | Evidence |
| ---: | --- | --- | --- |
| 1 | Repo hygiene & secret scan | **PASS** | `git status -sb` clean; 14 tags (`phase-1`..`phase-7`, `v0.1.0`, `phase-9`..`phase-13`, `phase-15`); `git check-ignore .env` → `.env`; 42 `.expiry_cache/` files & 3 `results/` files tracked; `git grep` + `git log -p --all` found **0 real credentials** (14 `sk-` hits in `tests/` are synthetic scrubber fixtures). |
| 2 | Code quality (`make check`) | **FIXED** | `ruff check .` & `ruff format --check .` passed (100 files). Initial full `pytest -q` had 123/124 passing (`tests/test_llm_providers.py:238` expected comma instead of semicolon in `LLMCacheMissError`). Fixed in `75d8fd0`; re-ran `tests/test_llm_providers.py` (8/8 PASS → 124/124 total). |
| 3 | Task validity (20 tasks in Docker, `TZ=UTC`) | **FIXED** | `tests/test_tasks_validity.py` previously forced `docker_available=False` even when Docker was running, masking `next_weekday` on Windows IST host fallback. Fixed in `095b5ab` to use Docker when available; verified `next_weekday` inside Linux Docker (`ref passed: True`, `naive passed: False`, `Output mismatch: expected '2028-01-07' (str), got '2027-12-31' (str)`). All 20/20 tasks valid. |
| 4 | Sandbox security | **PASS** | Live Docker tests in `tests/test_sandbox.py` passed during full suite (no network, read-only rootfs, timeout kill, memory/PIDs limits, refusal without Docker). |
| 5 | Robustness & prompt-injection defence | **PASS** | `tests/test_robustness.py` and `tests/test_analyzer.py` passed (empty code, syntax errors, missing entrypoint, 1 MB file, infinite loop, network/file-write attempts, non-deterministic `inconclusive` verdict, huge output, adversarial comments with mandatory baseline rules). |
| 6 | Benchmark integrity | **OPEN** | **(6a)** `expiry/bench.py` counts `gemini-helium`'s 8 Free-Tier HTTP 429 generation errors inside `failed_runs` (`8/20 = 40.0%`) rather than excluding generation errors from code failure rate (`0/12` completed). Not changed per ground rule ("If a fix would change any reported benchmark number, STOP and report it"). **(6b)** `gemini-3.5-flash-lite` has `20/20` completed; `gemini-helium` has `12/20` completed + `8/20` missing (HTTP 429). **(6c–6e)** `make reproduce` offline 0 network calls (20/20 cache hits), held-out repair check, and Wilson 95% CIs all PASS. |
| 7 | Number consistency & placeholders | **OPEN** | Leftover placeholders found: `README.md:93` (`[RESULTS PENDING: run make bench]`), `docs/MODELS_AND_DATA.md:20` (`[RESULTS PENDING: run make bench]`), `docs/WHY_GENAI.md:9` (`[RESULTS PENDING: run make ablate]`), `docs/SCALING.md` (`[RESULTS PENDING: run make bench with verified prices.yaml]`), and `docs/COMPARISON.md:21` (intentional `[VERIFY]`). Left untouched until Check 6a is decided. |
| 8 | Mutation testing & ablation | **OPEN** | `make mutate` is not built. `make ablate` (`--mode replay`) fails with `LLMCacheMissError` because `analysis_proposal` calls for cached benchmark samples have not been populated in `.expiry_cache/` via a live ablation run (works in `--mode mock`, verified by `tests/test_ablate.py`). |
| 9 | Web app & accessibility | **PASS** | `tests/test_demo_offline.py`, `tests/test_web_trust_and_feedback.py`, and `tests/test_web_accessibility.py` all passed (end-to-end demo flow, Recorded demo badge, Simple mode, Trust panel, confidence labels, `feedback.jsonl`, WCAG AA contrast >=4.5:1, ARIA, keyboard/focus, reduced-motion, 200% zoom, `strings.json`). Note: Playwright is not installed in `.venv`, so headless screenshots in `docs/screenshots/` were not generated. |
| 10 | Fresh clone (`make judge`, network blocked) | **FIXED** | Cloned into temp dir without `.env` and with `OPENAI_BASE_URL=http://127.0.0.1:9`: Step 1 (`Offline benchmark reproduction`: PASS, 20/20 cache hits) and Step 3 (`Demo server health`: PASS, HTTP 200 `response_source=recorded`) passed; Step 2 failed on `next_weekday` due to Windows subprocess fallback in `test_tasks_validity.py`. Fixed root cause in `095b5ab` and re-verified `next_weekday` PASS in Docker. |
| 11 | Docs & links | **PASS** | All 12 docs (`README.md`, `RUNNING.md`, `docs/*.md`) exist with **0 broken internal links**. `docs/HONEST_STATUS.md` matches real code state (explicitly marking `AnthropicProvider`, Windows fallback, and `gemini-helium` 12/20 coverage as Partly working). |
| 12 | CI workflows | **PASS** | `.github/workflows/ci.yml` and `.github/workflows/doomsday-clock-check.yml` are valid YAML and match `Makefile` commands (`ruff check .`, `ruff format --check .`, `pytest`). |

---

## Fixes Made During Audit

- `75d8fd0` — `fix(test): align replay cache-miss error punctuation` (`tests/test_llm_providers.py` updated to match Phase 15 semicolon wording `"not in cache; run with LLM_MODE=live and your own key"`).
- `095b5ab` — `fix(test): use Docker in task validity tests when available` (`tests/test_tasks_validity.py` now runs inside Linux Docker when available instead of forcing Windows subprocess fallback that masked `next_weekday`).

---

## Open Problems

1. **Check 6a/6b — Generation errors counted as code failures + incomplete `gemini-helium` coverage:** In `results/runs/20261226T112251Z/summary.md`, `gemini-helium`'s 8 Free-Tier HTTP 429 errors are counted in `Failed / Total` (`8/20 = 40.0%`, Oracle A) instead of reporting `0/12` code failures + `8` generation errors separately. Fixing `expiry/bench.py` would change reported benchmark numbers, so per ground rules this is reported for owner approval.
2. **Check 7 — Leftover `[RESULTS PENDING]` placeholders in docs:** `README.md:93`, `docs/MODELS_AND_DATA.md:20`, `docs/WHY_GENAI.md:9`, and `docs/SCALING.md` still contain `[RESULTS PENDING...]` placeholders (plus intentional `[VERIFY]` in `docs/COMPARISON.md`).
3. **Check 8 — `make ablate` requires cached `analysis_proposal` entries & `make mutate` not built:** Running `make ablate` (`--mode replay`) raises `LLMCacheMissError` until a live ablation run populates `analysis_proposal` cache entries (or `--mode mock` is used). Mutation testing (`make mutate`) was not built in Phases 1–15.

---

## Known Limitations

- **Python only:** Evaluates self-contained Python 3.11+ functions only.
- **Simulated Python clock only:** `time-machine` intercepts Python-level clock reads inside the sandbox; external databases, network services, and non-Python processes are not simulated.
- **Clean != guaranteed safe:** *"No failure found (not a safety guarantee)"* means no bug triggered under the tested dates, time zones, and approved rules.
- **Windows subprocess fallback:** `time.tzset()` is POSIX-only; full timezone shifting requires the Linux Docker sandbox.
- **Unverified `prices.yaml` & untested live `AnthropicProvider`:** `prices.yaml` contains `null` placeholders until verified by the user; `AnthropicProvider` is unit-tested with mocked HTTP only.
