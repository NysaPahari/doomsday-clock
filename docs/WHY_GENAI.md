# Why GenAI? (And Why Not Just Rules?)

Expiry Date's core guarantee is that **verdicts come from executing code in a hardened sandbox, never from an LLM judging code**. That immediately raises a fair engineering question: *if deterministic execution and a fixed list of calendar hazards do the real verification, why involve GenAI at all?*

This document answers that question plainly, separates GenAI's four roles by necessity, and defines the three-way ablation experiment (`make ablate` / `python -m expiry ablate`) that measures whether each LLM-assisted step actually improves outcomes over a `--no-llm` deterministic baseline.

## Measured Ablation Results

Measured on **2026-12-27** (`results/ablation/summary.md`, source run `results/runs/20261226T120913Z/raw.jsonl`, helper model `gemini-3.5-flash-lite`, `10` evaluated code samples, reproduced offline via `make ablate`):

| Configuration | Failures Found (95% Wilson CI) | LLM-Only Failures (95% Wilson CI) | False Alarms (95% Wilson CI) | Repair Success (95% Wilson CI) |
| --- | --- | --- | --- | --- |
| (a) Baseline (no LLM) | 0/10 0.0% (0.0%–27.8%) | — | 0/10 0.0% (0.0%–27.8%) | — |
| (b) Baseline + LLM rules/dates | 7/10 70.0% (39.7%–89.2%) | 7/10 70.0% (39.7%–89.2%) | 7/10 70.0% (39.7%–89.2%) | — |
| (c) Full pipeline + repair | 1/10 10.0% (1.8%–40.4%) | — | 0/10 0.0% (0.0%–27.8%) | 0/1 0.0% (0.0%–79.3%) |

To reproduce these results offline from the committed cache:

```bash
python -m expiry ablate --mode replay
# or via Makefile:
make ablate
```

The command compares three configurations on the exact same set of cached model-generated code samples and writes `results/ablation/summary.md` and `results/ablation/summary.json`:

1. **(a) Baseline (`--no-llm`)**: Deterministic execution only. Tests every sample against a fixed calendar of risky instants (`expiry/baseline.py:FIXED_RISKY_DATES` — month-ends, leap day `2028-02-29`, non-leap century `2100-02-28`, DST transitions, year-ends, and the 32-bit Unix epoch boundary `2038-01-19`), four fixed time zones (`UTC`, `Asia/Kolkata`, `America/Los_Angeles`, `Pacific/Kiritimati`), and generic baseline oracles (crash/timeout, timezone metamorphic check, differential check when a reference exists). Zero LLM calls.
2. **(b) Baseline + LLM rules & dates**: Runs the mandatory deterministic baseline *plus* LLM-proposed task-specific invariants and risky dates (validated against a Pydantic schema with one retry and safe fallback to the baseline).
3. **(c) Full pipeline (with repair)**: Adds LLM-proposed code repair with held-out date retesting and human approval gating.

For each configuration, the ablation reports (with Wilson 95% confidence intervals):
- **Failures found**: samples where at least one hard oracle failed.
- **LLM-only failures**: failures detected by (b) that (a) missed. If this number is 0, LLM-assisted rule and date proposal added no detection value on that sample set.
- **False alarms**: reported failures that the hand-written reference solution *also* exhibits under the same rules and dates.
- **Repair success rate** (configuration c): fraction of failing samples where a proposed fix passes both the original failing cases and held-out dates the fixer never saw.

## Independent Holdout Mutation Evidence

To evaluate the deterministic oracles themselves without overfitting to the AST mutation operators, 16 hand-written holdout mutants were frozen in commit `dd2bdcd` (`mutants_holdout/MANIFEST.md`) before running in Docker (`TZ=UTC`). Measured in `results/mutation_holdout/summary.md` (`2026-12-29`): **`15/16` killed (`93.8%`, 95% Wilson CI `71.7%–98.9%`)**. One survivor (`H05`, `indian_fiscal_year` starting in March) exposed a missing mid-March case, fixed afterwards in commit `0ffdbfe`, recorded as post-hoc in `results/mutation_holdout/posthoc_H05.md`, and **not** part of the independent score. These mutants were written by the same AI tool that built the oracles, so a human-written set would be a stronger test.

## GenAI's Four Roles (Ranked from Least to Most Necessary)

### 1. Risky-Date Selection — **Least Necessary**
Calendar and time-zone bugs cluster around a small, well-known set of instants: month-ends (`Jan 31`, `Mar 31`), leap days (`2028-02-29`), century non-leap years (`2100-02-28`), DST spring-forward/fall-back transitions, year-end rollovers, and `2038-01-19T03:14:07Z`. A fixed deterministic list (`--no-llm`) plus a single-process daily scan across 2027–2040 covers these hazards deterministically with zero API cost and zero hallucination risk. An LLM proposing dates is redundant for standard calendar code and only occasionally helpful for domain-specific dates (e.g., fiscal-year boundaries). If the ablation shows no `llm_only_failures` from LLM-proposed dates, this role can be turned off with `--no-llm`.

### 2. Plain-Language Explanation — **Least Necessary (Convenience Only)**
Translating a failing oracle trace into a one-sentence business impact statement improves readability in the web UI, but contributes nothing to bug detection or correctness. Because LLMs can invent dates or values not present in the execution trace, `expiry/explainer.py` runs a strict grounding check (`is_explanation_grounded`): if the LLM mentions any date, number, or backticked identifier absent from the run data, Expiry Date discards the model output and falls back to a deterministic template sentence (`template_explanation`). The system works cleanly without LLM explanations.

### 3. Rule Proposal (Task-Specific Invariants) — **Conditionally Useful**
When evaluating user-pasted code that has no hand-written reference solution, deterministic rules alone can still catch crashes, timeouts, and time-zone sensitivity (Oracles A and D), and static checks can flag stale assumptions (Oracle E), but they cannot know domain invariants such as *"adding 1 month must advance the calendar month by exactly 1"* or *"age must be non-negative"*. Here an LLM can propose candidate invariants from `INVARIANT_REGISTRY` for a human to review and approve before execution. Even so:
- The mandatory baseline rules (`crash_and_timeout`, `timezone_metamorphic`, `differential_when_reference_exists`) always run regardless of what the LLM proposes (defending against prompt injection in untrusted code comments).
- Structured output is validated with Pydantic (`expiry/llm/structured.py`), retried once on invalid JSON, and falls back to the baseline rather than crashing.
- If the ablation shows `llm_only_failures == 0` or elevated false alarms on the benchmark suite, rule proposal provides no net benefit when a reference solution or fixed baseline already exists.

### 4. Automated Repair (with Held-Out Retesting) — **Most Distinctively GenAI**
Deterministic rules can detect a bug and shrink it to a minimal failing date, but they cannot synthesize a general patch for arbitrary Python code. Repair is the one role where GenAI provides a capability that fixed rules do not have—provided it is tightly constrained:
- The fixer receives only the failing code and failing cases, **never** the reference solution.
- Every proposed fix is re-executed in the sandbox on both the original failing cases and held-out dates the model never saw.
- Nothing is applied without explicit human approval recorded in the append-only audit log.

## Summary: When to Use `--no-llm` vs Full Pipeline

- Use **`--no-llm`** whenever you want zero-cost, zero-variance, offline detection of crashes, timeouts, leap-day/month-end/DST/2038 bugs, and time-zone sensitivity.
- Use **LLM-assisted analysis + repair** only when you want candidate task-specific invariants for user-pasted code (with human approval) or automated patch generation verified against held-out dates.
- **Limitations:** Expiry Date supports Python only, simulates Python-level clock reads only, and a clean result means no failure was found under the tested cases—never a formal safety guarantee.
