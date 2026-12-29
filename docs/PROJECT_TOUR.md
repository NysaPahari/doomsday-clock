# Expiry Date (`doomsday-clock`) — Project Tour

## 1. Folder Tree (2 Levels Deep)

- `.github/` (2 files) — CI workflows (`workflows/`: 2 files — `ci.yml`, `doomsday-clock-check.yml`)
- `docs/` (11 files) — architecture, responsible AI, models/data, honest status, ablation/scaling/fairness/comparison/validation docs, `examples/` (1 file — real DST bug)
- `examples/` (4 files) — 3 constructed realistic scenarios (subscription, exam deadline, medicine reminder) + README
- `expiry/` (48 files) — core Python package:
  - `llm/` (8) — provider interface (Anthropic, OpenAI/Gemini), disk cache, secret scrubber, structured schemas, usage tracking
  - `oracles/` (7) — Oracles A–E, invariant registry, timezone metamorphic check, static AST warnings
  - `safety/` (3) — append-only JSONL audit log and human approval gate
  - `sandbox/` (4) — hardened Docker runner (`Dockerfile.sandbox`) and frozen-time `time-machine` harness
  - `server/` (2) — FastAPI endpoints (`/api/analyze`, `/api/run`, `/api/fix`, `/api/results`, `/api/feedback`)
  - `tasks/` (3) — Pydantic task schema and YAML loader
  - `web/` (6) — vanilla HTML/CSS/JS UI, `strings.json`, accessibility/simple mode/trust panel
- `mutants_holdout/` (2 files) — frozen 16-mutant independent holdout manifest (`dd2bdcd`) and JSON specs
- `results/` (40 files) — committed offline artifacts: `runs/` (24), `mutation/` (9), `mutation_holdout/` (3), `ablation/` (2), `repair_experiment/` (2)
- `tasks/` (20 files) — 20 self-authored core benchmark YAML tasks (reference + naive + risky cases)
- `tasks_extended/` (8 files) — 8 separate realistic tasks isolated from the core 20-task benchmark
- `tests/` (43 files) — unit, validity, sandbox security, robustness, grounding, accessibility, and replay tests

## 2. Pipeline (Generate -> Analyze -> Run -> Shrink -> Explain -> Fix)

1. **Generate:** `expiry/llm/providers.py`, `expiry/llm/cache.py`, `expiry/llm/scrubber.py`, `expiry/runner.py` (scrub secrets, call provider or disk cache).
2. **Analyze:** `expiry/analyzer.py`, `expiry/baseline.py`, `expiry/llm/structured.py` (propose rules/dates with Pydantic validation + mandatory baseline + human approval).
3. **Run:** `expiry/sandbox/runner.py`, `expiry/sandbox/harness.py`, `expiry/oracles/runner.py` (execute in hardened Docker across 2027–2040 & Oracles A–E).
4. **Shrink:** `expiry/shrinker.py` (minimize failing inputs and write replayable `ReplayReport` JSON).
5. **Explain:** `expiry/explainer.py` (grounded 1-sentence impact summary; falls back to template if ungrounded).
6. **Fix:** `expiry/fixer.py`, `expiry/safety/audit.py` (propose patch without reference solution, retest on original + held-out dates, require approval).

## 3. Oracles A–E

- **Oracle A (`expiry/oracles/runner.py`):** crashes, timeouts (20s), or wrong return type.
- **Oracle B (`expiry/oracles/runner.py`):** differential check vs hand-written reference at the same frozen instant & TZ.
- **Oracle C (`expiry/oracles/invariants.py`):** named domain invariants (`non_negative`, `valid_iso_date`, `tz_aware_iso_datetime`, `exact_month_offset`, etc.).
- **Oracle D (`expiry/oracles/timezone.py`):** metamorphic timezone check across `UTC`, `Asia/Kolkata`, `America/Los_Angeles`, `Pacific/Kiritimati`.
- **Oracle E (`expiry/oracles/static_warnings.py`):** AST warnings for stale assumptions (hardcoded years, `utcnow`, naive/aware mixing); warnings never fail a run.

## 4. Headline Results

- **Benchmark (`results/runs/20261228T144244Z/summary.md`):** 20 tasks × 1 sample, 0 gen errors — `gemini-helium`: `0/20` failed (`0.0%`, 95% CI `0.0%–16.1%`); `gemini-3.5-flash-lite`: `1/20` failed (`5.0%`, 95% CI `0.9%–23.6%`, `duration_between_local_times` DST bug on `2028-03-12T08:00:00+00:00`, repair `0/1`).
- **AST Mutation (`results/mutation/summary.md` -> `results/mutation/20261227T131532Z_same_mutants/summary.md`):** `37/55` (`67.3%`, CI `54.1%–78.2%`) before -> `42/55` (`76.4%`, CI `63.6%–85.6%`) after adding cases for 5 real gaps on the exact same 55 mutants (13 equivalent survivors remain).
- **Independent Holdout Mutation (`results/mutation_holdout/summary.md`, frozen `dd2bdcd`):** `15/16` killed (`93.8%`, CI `71.7%–98.9%`). Survivor `H05` (`indian_fiscal_year`) fixed post-hoc in `0ffdbfe` (`results/mutation_holdout/posthoc_H05.md`, excluded from score).
- **Ablation (`results/ablation/summary.md`, 10 samples):** Baseline `--no-llm`: `0/10` fail, `0/10` false alarms; Baseline + unreviewed LLM rules: `7/10` fail (`7/10` false alarms); Full pipeline: `1/10` real fail, `0/10` false alarms, `0/1` repair.
- **Repair Experiment (`results/repair_experiment/summary.md`):** 1 task (`duration_between_local_times`), `0/3` completed on `gemini-3.5-flash-lite`; Attempt 4 (`gemini-helium`) marked `not run (quota)`.

## 5. User Commands

| Command | API Key? | Docker? | Purpose |
| --- | --- | --- | --- |
| `make check` (`ruff` + `pytest`) | No | Yes (validity/docker tests) | Lint, format check, and full test suite |
| `python -m expiry judge --quick` / `judge` | No | Yes | Offline repro + validity + demo health (5 or 20 tasks) |
| `make reproduce` / `python -m expiry bench --mode replay ...` | No | Yes | Reproduce benchmark offline from `.expiry_cache/` |
| `make demo` / `python -m expiry serve --mode replay --cache-dir demo_cache` | No | Yes (or `ALLOW_UNSAFE_SUBPROCESS=1`) | Offline web UI with pre-recorded `demo_cache/` |
| `python -m expiry check <file.py> --no-llm` | No | Yes | Deterministic baseline scan on your code |
| `python -m expiry check <file.py> --fast --mode live` | Yes | Yes | Baseline + 1 LLM call on your code |
| `python -m expiry replay <report_id> <case_id>` | No | Yes | Re-run a shrunken failing case |
| `make mutate` / `python -m expiry mutate` | No | Yes | Run AST mutation suite against reference solutions |
| `make ablate` / `python -m expiry ablate --mode replay` | No | Yes | Reproduce 3-way ablation offline |
| `python -m expiry bench --models ... --mode live` | Yes | Yes | Run live benchmark with your own key |

## 6. Five Files a Judge Should Open First

1. `README.md` — overview, Doomsday Clock summary, headline numbers, and limitations.
2. `RUNNING.md` — verified quick start, offline reproduction, live setup, and troubleshooting.
3. `results/runs/20261228T144244Z/summary.md` — full 20/20 vs 20/20 measured benchmark report.
4. `docs/HONEST_STATUS.md` — component-by-component status derived from code and tests.
5. `AUDIT_REPORT.md` — 12-point verification audit with exact evidence and known limitations.
