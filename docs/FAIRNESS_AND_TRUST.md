# Fairness and Trust

Expiry Date is a verification tool for **Python source code**, not for people. It does not score, rank, profile, or make decisions about individuals, so there is no demographic bias in the target of evaluation.

That does not mean the tool is free of risk or blind spots. This document states the real risks plainly and describes the concrete UI and engineering controls built to address them.

## Real Risks & Limitations

### 1. LLM Explanations, Rule Proposals, and Fixes Can Be Wrong
Even though every pass/fail verdict comes from **executing code in a sandbox**, Expiry Date uses an LLM for optional assistance: proposing invariants and risky dates, writing one-sentence impact explanations, and suggesting code fixes. Each of those outputs can be mistaken or misleading.

**Mitigations built into Expiry Date:**
- **No auto-apply:** Every AI-proposed rule and every AI-proposed fix is shown to the user for explicit approval before anything executes or is applied, and approvals are logged in the append-only audit trail (`results/audit.jsonl`).
- **Grounding check on explanations:** `expiry/explainer.py` verifies that every date, number, and backticked identifier in an LLM explanation appears in the actual run data; otherwise it discards the model output and falls back to a deterministic template sentence.
- **Held-out retesting on fixes:** Proposed fixes are re-executed inside the sandbox on both the original failing cases and held-out dates the fixer never saw, and the fixer never sees the reference solution.
- **User feedback loop:** Every result in the web UI includes a visible **"Report a wrong result"** button that saves feedback locally (after secret scrubbing) to `feedback.jsonl` and logs an audit event.

### 2. Task Suite Selection Bias (Author Choices & Calendar Coverage)
The 20 benchmark tasks in `tasks/` reflect the deliberate choices of the authors rather than a universal distribution of all date/time software:
- **Included deliberately:** Gregorian leap days (`2028-02-29`), non-leap century (`2100-02-28`), month-end clamping, US/EU DST transitions, half-hour offsets (`Asia/Kolkata`, IST), extreme positive offsets (`Pacific/Kiritimati`, `UTC+14`), the 32-bit Unix epoch boundary (`2038-01-19`), ISO week numbering, and the **Indian fiscal year** (`April 1 – March 31`).
- **Not covered:** Non-Gregorian calendar systems (such as Hijri/Islamic, Hebrew, Bikram Sambat, Chinese lunar, or Japanese imperial era calendars), leap seconds, and locale-specific public-holiday calendars.
- **Consequence:** A model or user function that passes all 20 tasks has only been tested against the Gregorian + IANA time-zone hazards listed above.

### 3. Sandbox Scope: Pure Python Only, No External Services
The hardened Docker sandbox runs with `--network none`, `--read-only`, and `time-machine` inside Python 3.11+:
- **What it can judge:** Self-contained Python functions whose time reads go through Python's standard clock interfaces.
- **What it cannot judge:** Code written in other languages; code that depends on live databases, HTTP APIs, message queues, or persistent filesystem state; and native C/Rust extensions or OS daemons that bypass Python-level clock hooks.

## Transparency & Accessibility Controls

- **Trust Panel on Every Result:** Explicitly separates *What was tested*, *What was NOT tested*, *Where AI was involved*, and *What was measured by running code*.
- **Plain-Language Confidence Labels:** Every verdict uses one of four explicit labels so users never over-interpret a result:
  - *Failure proven (replay it yourself)*
  - *Warning (stale-assumption pattern, not proven)*
  - *No failure found (not a safety guarantee)*
  - *Inconclusive*
- **Simple Mode & Accessibility:** A Simple/Advanced toggle lets non-developers (such as students or small-business owners) view the Doomsday Clock date, plain-language impact, and suggested fix without technical jargon. All UI strings live in `expiry/web/strings.json` for future translation, and automated tests verify WCAG AA contrast, ARIA landmarks/labels, keyboard navigation, reduced-motion support, and 200% zoom layout safety.
