# Responsible AI & Safeguards

Expiry Date is designed around verifiable execution, human oversight, privacy protection, and honest reporting.

## Core Principles

1. **Verdicts come from execution, never LLM-as-judge.**
   Pass/fail verdicts are computed exclusively by executing Python code in an isolated sandbox and evaluating Oracles A–D. LLMs are used only to generate candidate code, propose editable rules/dates, explain verified failures in plain language, and propose fixes.

2. **Secret scrubbing before any model call.**
   All text sent to an LLM provider passes through `expiry/safety/scrubber.py`, which redacts Anthropic, OpenAI, Google, AWS, GitHub, and Slack tokens, Bearer/Basic authorization headers, URL credentials, password/token assignments, and PEM private key blocks.

3. **Human-in-the-loop approval gates.**
   - **Rule approval:** `propose_analysis()` returns an unapproved `AnalysisProposal`. Attempting to run code before explicit approval raises `ApprovalRequiredError` (HTTP 403 in the web API).
   - **Fix approval:** `propose_fix()` returns an unapproved `FixProposal`. Attempting to apply a fix without explicit approval raises `FixApprovalRequiredError`.

4. **No reference leakage & held-out verification.**
   `fixer.py` sends only the failing code and failing cases to the model — never the task's `reference_solution`. Proposed fixes are retested on both the original cases and held-out future dates unseen by the fixer prompt.

5. **Append-only audit log.**
   All governance events (`proposal_created`, `proposal_approved`, `scan_executed`, `replay_executed`, `fix_proposed`, `fix_approved`, `fix_applied`) are appended as immutable JSONL lines in `results/audit.jsonl`.

6. **Sandboxed execution by default.**
   Untrusted code runs inside a locked-down, non-root, network-disabled, read-only Docker container with strict CPU, memory, PID, and timeout limits. If Docker is unavailable, Expiry Date refuses to run untrusted code unless `ALLOW_UNSAFE_SUBPROCESS=1` is explicitly set.

7. **Accessible UI design.**
   The web interface uses vanilla HTML/CSS/JS with keyboard navigation, skip-to-content links, ARIA landmarks and live regions, AA contrast, and status indicators that always pair text with an icon (never colour alone).

8. **Honest limitations.**
   - Expiry Date supports **Python 3.11+ only**.
   - **A clean result is not a safety guarantee.** Passing all tested dates, time zones, and invariants means no failure was found under those specific checks, not that the code is free of bugs.
   - Documentation never contains fabricated benchmark numbers. Until a live benchmark is run, docs display `[RESULTS PENDING: run make bench]`.
