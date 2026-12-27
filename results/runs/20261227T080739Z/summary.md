# Expiry Date Benchmark Summary (`20261227T080739Z`)

- **Mode:** `live`
- **Models:** `gemini-helium`, `gemini-3.5-flash-lite`
- **Tasks (20):** add_months, age_in_months, billing_cycle_end, calculate_age, countdown_to_event, days_until_deadline, duration_between_local_times, elapsed_working_days, indian_fiscal_year, is_business_day, iso_week_number, last_day_of_month, medicine_reminder_times, midnight_rollover_ist, next_weekday, quarter_of_year, session_expiry, subscription_renewal, trial_expiry, unix_timestamp_2038
- **Samples per task:** 1

> **WARNING — INCOMPLETE COMPARISON:** More than 10% of generations failed to complete for `gemini-helium` (e.g., HTTP errors or empty/blocked responses). Failure rates below are computed over **completed** generations only; generation errors are listed separately and never counted as code failures.

| Model | Completed / Total | Failure Rate (95% Wilson CI) | Generation Errors | Oracle A | Oracle B | Oracle C | Oracle D | Warnings (E) | Median Earliest Failing Date | Repair Success (95% Wilson CI) |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `gemini-helium` | 17/20 | 0/17 0.0% (0.0%–18.4%) | 3 (15.0%) INCOMPLETE | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) | 0 | `—` | — |
| `gemini-3.5-flash-lite` | 20/20 | 1/20 5.0% (0.9%–23.6%) | 0 (0.0%) | 0 (0.0%) | 1 (5.0%) | 0 (0.0%) | 0 (0.0%) | 0 | `2028-03-12T08:00:00+00:00` | 0/1 0.0% (0.0%–79.3%) |

## Common-Tasks Comparison

> **Note:** Models were not evaluated on the same tasks. Cross-model comparisons are only valid on the common subset of **17** task(s) completed by all models.

- **Common tasks (17):** add_months, age_in_months, billing_cycle_end, calculate_age, countdown_to_event, days_until_deadline, duration_between_local_times, elapsed_working_days, indian_fiscal_year, is_business_day, iso_week_number, medicine_reminder_times, next_weekday, quarter_of_year, session_expiry, subscription_renewal, trial_expiry

| Model | Completed on Common Subset | Failure Rate on Common Subset (95% Wilson CI) |
| --- | ---: | --- |
| `gemini-helium` | 17/17 | 0/17 0.0% (0.0%–18.4%) |
| `gemini-3.5-flash-lite` | 17/17 | 1/17 5.9% (1.1%–27.0%) |

## Cost & Latency

- **Full run tokens:** 4,732 input / 4,553 output (9,285 total)
- **Estimated full run cost:** unconfigured (`prices.yaml`)
- **Full run wall-clock time:** 2056.75s
- **Time share (sandbox vs model wait):** 54.7% sandbox (863.34s) vs 45.3% model (714.65s)
- **Cache hits / misses:** 32 hits / 8 misses
- **Concurrency:** `--jobs 1` (max 4 parallel sandboxes) (serial run)

### Per Model

| Model | Input Tokens | Output Tokens | Est. Cost (USD) | Wall Time | Sandbox Share | Model Share | Cache Hits/Misses |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `gemini-helium` | 2,501 | 2,149 | unconfigured (`prices.yaml`) | 1104.85s | 35.3% | 64.7% | 12/8 |
| `gemini-3.5-flash-lite` | 2,231 | 2,404 | unconfigured (`prices.yaml`) | 473.15s | 100.0% | 0.0% | 20/0 |

### Per Task

| Task | Input Tokens | Output Tokens | Est. Cost (USD) | Wall Time | Sandbox Share | Model Share |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `add_months` | 283 | 300 | unconfigured (`prices.yaml`) | 73.98s | 100.0% | 0.0% |
| `age_in_months` | 241 | 227 | unconfigured (`prices.yaml`) | 35.45s | 100.0% | 0.0% |
| `billing_cycle_end` | 271 | 322 | unconfigured (`prices.yaml`) | 55.62s | 100.0% | 0.0% |
| `calculate_age` | 228 | 213 | unconfigured (`prices.yaml`) | 42.98s | 100.0% | 0.0% |
| `countdown_to_event` | 283 | 495 | unconfigured (`prices.yaml`) | 44.15s | 100.0% | 0.0% |
| `days_until_deadline` | 251 | 169 | unconfigured (`prices.yaml`) | 42.12s | 100.0% | 0.0% |
| `duration_between_local_times` | 281 | 422 | unconfigured (`prices.yaml`) | 44.84s | 100.0% | 0.0% |
| `elapsed_working_days` | 267 | 455 | unconfigured (`prices.yaml`) | 42.62s | 100.0% | 0.0% |
| `indian_fiscal_year` | 257 | 240 | unconfigured (`prices.yaml`) | 43.28s | 100.0% | 0.0% |
| `is_business_day` | 213 | 83 | unconfigured (`prices.yaml`) | 64.87s | 100.0% | 0.0% |
| `iso_week_number` | 243 | 84 | unconfigured (`prices.yaml`) | 43.22s | 100.0% | 0.0% |
| `last_day_of_month` | 103 | 42 | unconfigured (`prices.yaml`) | 21.45s | 100.0% | 0.0% |
| `medicine_reminder_times` | 307 | 367 | unconfigured (`prices.yaml`) | 44.06s | 100.0% | 0.0% |
| `midnight_rollover_ist` | 119 | 109 | unconfigured (`prices.yaml`) | 21.83s | 100.0% | 0.0% |
| `next_weekday` | 258 | 219 | unconfigured (`prices.yaml`) | 135.06s | 32.5% | 67.5% |
| `quarter_of_year` | 221 | 113 | unconfigured (`prices.yaml`) | 211.12s | 20.2% | 79.8% |
| `session_expiry` | 240 | 108 | unconfigured (`prices.yaml`) | 79.17s | 52.6% | 47.4% |
| `subscription_renewal` | 283 | 458 | unconfigured (`prices.yaml`) | 378.78s | 13.1% | 87.0% |
| `trial_expiry` | 256 | 97 | unconfigured (`prices.yaml`) | 131.31s | 32.9% | 67.1% |
| `unix_timestamp_2038` | 127 | 30 | unconfigured (`prices.yaml`) | 22.05s | 100.0% | 0.0% |

> **Note:** Python only. A clean result means no failure was found under the tested dates, time zones, and oracles — not a guarantee of correctness or safety.
