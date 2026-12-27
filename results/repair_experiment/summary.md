# Repair Experiment: `duration_between_local_times`

- **Date:** 2026-12-27
- **Target failing code:** Cached `gemini-3.5-flash-lite` failure from `results/runs/20261226T112251Z` (DST spring-forward `2028-03-12`: returned `86400` instead of `82800`).
- **Total live API calls made:** 3 (cap: < 6; all successful responses cached in `.expiry_cache/`).
- **Completed attempts:** `0/3` succeeded (`0.0%` over completed attempts; `1` attempt marked `not run (quota)` and excluded from all counts and rates).

> **Scope disclaimer:** This experiment tests **one failing task only** (`duration_between_local_times`), so **no general repair rate is claimed**.

| Attempt | Fixer Model | Temp | Cached | Status | Passed Original | Passed Held-Out | Repair Succeeded | Notes |
| ---: | --- | ---: | --- | --- | --- | --- | --- | --- |
| 1 | `gemini-3.5-flash-lite` | 0.0 | True | `fail` | False | False | False | Original: Output mismatch: expected 82800 (int), got 86400 (int) |
| 2 | `gemini-3.5-flash-lite` | 0.3 | False | `fail` | False | False | False | Original: Output mismatch: expected 82800 (int), got 86400 (int) |
| 3 | `gemini-3.5-flash-lite` | 0.7 | False | `fail` | False | False | False | Original: Output mismatch: expected 82800 (int), got 86400 (int) |
| 4 | `gemini-helium` | 0.0 | False | `not run (quota)` | — | — | — | HTTP 429 (Retry-After=None; daily free-tier quota resets midnight PT / 1:30 PM IST); excluded from all counts and rates |
