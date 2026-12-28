# Expiry Date Benchmark Summary (`20261228T144244Z`)

- **Mode:** `replay`
- **Suite:** `core`
- **Models:** `gemini-helium`, `gemini-3.5-flash-lite`
- **Tasks (20):** add_months, age_in_months, billing_cycle_end, calculate_age, countdown_to_event, days_until_deadline, duration_between_local_times, elapsed_working_days, indian_fiscal_year, is_business_day, iso_week_number, last_day_of_month, medicine_reminder_times, midnight_rollover_ist, next_weekday, quarter_of_year, session_expiry, subscription_renewal, trial_expiry, unix_timestamp_2038
- **Samples per task:** 1

| Model | Completed / Total | Failure Rate (95% Wilson CI) | Generation Errors | Oracle A | Oracle B | Oracle C | Oracle D | Warnings (E) | Median Earliest Failing Date | Repair Success (95% Wilson CI) |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `gemini-helium` | 20/20 | 0/20 0.0% (0.0%–16.1%) | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) | 0 | `—` | — |
| `gemini-3.5-flash-lite` | 20/20 | 1/20 5.0% (0.9%–23.6%) | 0 (0.0%) | 0 (0.0%) | 1 (5.0%) | 0 (0.0%) | 0 (0.0%) | 0 | `2028-03-12T08:00:00+00:00` | 0/1 0.0% (0.0%–79.3%) |

## Cost & Latency

- **Full run tokens:** 5,188 input / 4,753 output (9,941 total)
- **Estimated full run cost:** unconfigured (`prices.yaml`)
- **Full run wall-clock time:** 575.69s
- **Time share (sandbox vs model wait):** 100.0% sandbox (1093.33s) vs 0.0% model (0.09s)
- **Cache hits / misses:** 40 hits / 0 misses
- **Concurrency:** `--jobs 2` (max 4 parallel sandboxes), observed speed-up `1.90x` (sum of per-sample wall time / run wall-clock; bounded by API rate limits and sandbox cap)

### Per Model

| Model | Input Tokens | Output Tokens | Est. Cost (USD) | Wall Time | Sandbox Share | Model Share | Cache Hits/Misses |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `gemini-helium` | 2,957 | 2,349 | unconfigured (`prices.yaml`) | 566.85s | 100.0% | 0.0% | 20/0 |
| `gemini-3.5-flash-lite` | 2,231 | 2,404 | unconfigured (`prices.yaml`) | 526.57s | 100.0% | 0.0% | 20/0 |

### Per Task

| Task | Input Tokens | Output Tokens | Est. Cost (USD) | Wall Time | Sandbox Share | Model Share |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `add_months` | 283 | 300 | unconfigured (`prices.yaml`) | 76.08s | 100.0% | 0.0% |
| `age_in_months` | 241 | 227 | unconfigured (`prices.yaml`) | 37.31s | 100.0% | 0.0% |
| `billing_cycle_end` | 271 | 322 | unconfigured (`prices.yaml`) | 60.27s | 100.0% | 0.0% |
| `calculate_age` | 228 | 213 | unconfigured (`prices.yaml`) | 38.33s | 100.0% | 0.0% |
| `countdown_to_event` | 283 | 495 | unconfigured (`prices.yaml`) | 55.31s | 100.0% | 0.0% |
| `days_until_deadline` | 251 | 169 | unconfigured (`prices.yaml`) | 37.83s | 100.0% | 0.0% |
| `duration_between_local_times` | 281 | 422 | unconfigured (`prices.yaml`) | 36.75s | 100.0% | 0.0% |
| `elapsed_working_days` | 267 | 455 | unconfigured (`prices.yaml`) | 37.36s | 100.0% | 0.0% |
| `indian_fiscal_year` | 257 | 240 | unconfigured (`prices.yaml`) | 40.00s | 100.0% | 0.0% |
| `is_business_day` | 213 | 83 | unconfigured (`prices.yaml`) | 62.95s | 100.0% | 0.0% |
| `iso_week_number` | 243 | 84 | unconfigured (`prices.yaml`) | 47.17s | 100.0% | 0.0% |
| `last_day_of_month` | 243 | 85 | unconfigured (`prices.yaml`) | 47.45s | 99.9% | 0.1% |
| `medicine_reminder_times` | 307 | 367 | unconfigured (`prices.yaml`) | 68.37s | 100.0% | 0.0% |
| `midnight_rollover_ist` | 271 | 225 | unconfigured (`prices.yaml`) | 44.61s | 100.0% | 0.0% |
| `next_weekday` | 258 | 219 | unconfigured (`prices.yaml`) | 105.02s | 100.0% | 0.0% |
| `quarter_of_year` | 221 | 113 | unconfigured (`prices.yaml`) | 144.75s | 100.0% | 0.0% |
| `session_expiry` | 240 | 108 | unconfigured (`prices.yaml`) | 39.20s | 100.0% | 0.0% |
| `subscription_renewal` | 283 | 458 | unconfigured (`prices.yaml`) | 38.65s | 100.0% | 0.0% |
| `trial_expiry` | 256 | 97 | unconfigured (`prices.yaml`) | 37.97s | 100.0% | 0.0% |
| `unix_timestamp_2038` | 291 | 71 | unconfigured (`prices.yaml`) | 38.05s | 100.0% | 0.0% |

> **Note:** Python only. A clean result means no failure was found under the tested dates, time zones, and oracles — not a guarantee of correctness or safety.
