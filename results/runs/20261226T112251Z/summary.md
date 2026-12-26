# Expiry Date Benchmark Summary (`20261226T112251Z`)

- **Mode:** `live`
- **Models:** `gemini-helium`, `gemini-3.5-flash-lite`
- **Tasks (20):** add_months, age_in_months, billing_cycle_end, calculate_age, countdown_to_event, days_until_deadline, duration_between_local_times, elapsed_working_days, indian_fiscal_year, is_business_day, iso_week_number, last_day_of_month, medicine_reminder_times, midnight_rollover_ist, next_weekday, quarter_of_year, session_expiry, subscription_renewal, trial_expiry, unix_timestamp_2038
- **Samples per task:** 1

> **WARNING — INCOMPLETE COMPARISON:** More than 10% of generations failed to complete for `gemini-helium` (e.g., HTTP errors or empty/blocked responses). Failure rates below are computed over **completed** generations only; generation errors are listed separately and never counted as code failures.

| Model | Completed / Total | Failure Rate (95% Wilson CI) | Generation Errors | Oracle A | Oracle B | Oracle C | Oracle D | Warnings (E) | Median Earliest Failing Date | Repair Success (95% Wilson CI) |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `gemini-helium` | 12/20 | 0/12 0.0% (0.0%–24.2%) | 8 (40.0%) INCOMPLETE | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) | 0 | `—` | — |
| `gemini-3.5-flash-lite` | 20/20 | 1/20 5.0% (0.9%–23.6%) | 0 (0.0%) | 0 (0.0%) | 1 (5.0%) | 0 (0.0%) | 0 (0.0%) | 0 | `2028-03-12T08:00:00+00:00` | 0/1 0.0% (0.0%–79.3%) |

## Common-Tasks Comparison

> **Note:** Models were not evaluated on the same tasks. Cross-model comparisons are only valid on the common subset of **12** task(s) completed by all models.

- **Common tasks (12):** add_months, age_in_months, billing_cycle_end, calculate_age, countdown_to_event, days_until_deadline, duration_between_local_times, elapsed_working_days, indian_fiscal_year, is_business_day, iso_week_number, medicine_reminder_times

| Model | Completed on Common Subset | Failure Rate on Common Subset (95% Wilson CI) |
| --- | ---: | --- |
| `gemini-helium` | 12/12 | 0/12 0.0% (0.0%–24.2%) |
| `gemini-3.5-flash-lite` | 12/12 | 1/12 8.3% (1.5%–35.4%) |

## Cost & Latency

- **Full run tokens:** 4,012 input / 4,074 output (8,086 total)
- **Estimated full run cost:** unconfigured (`prices.yaml`)
- **Full run wall-clock time:** 0.00s
- **Time share (sandbox vs model wait):** 0.0% sandbox (0.00s) vs 0.0% model (0.00s)
- **Cache hits / misses:** 5 hits / 35 misses
- **Concurrency:** `--jobs 1` (serial run)

### Per Model

| Model | Input Tokens | Output Tokens | Est. Cost (USD) | Wall Time | Sandbox Share | Model Share | Cache Hits/Misses |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `gemini-helium` | 1,781 | 1,670 | unconfigured (`prices.yaml`) | 0.00s | 0.0% | 0.0% | 3/17 |
| `gemini-3.5-flash-lite` | 2,231 | 2,404 | unconfigured (`prices.yaml`) | 0.00s | 0.0% | 0.0% | 2/18 |

### Per Task

| Task | Input Tokens | Output Tokens | Est. Cost (USD) | Wall Time | Sandbox Share | Model Share |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `add_months` | 283 | 300 | unconfigured (`prices.yaml`) | 0.00s | 0.0% | 0.0% |
| `age_in_months` | 241 | 227 | unconfigured (`prices.yaml`) | 0.00s | 0.0% | 0.0% |
| `billing_cycle_end` | 271 | 322 | unconfigured (`prices.yaml`) | 0.00s | 0.0% | 0.0% |
| `calculate_age` | 228 | 213 | unconfigured (`prices.yaml`) | 0.00s | 0.0% | 0.0% |
| `countdown_to_event` | 283 | 495 | unconfigured (`prices.yaml`) | 0.00s | 0.0% | 0.0% |
| `days_until_deadline` | 251 | 169 | unconfigured (`prices.yaml`) | 0.00s | 0.0% | 0.0% |
| `duration_between_local_times` | 281 | 422 | unconfigured (`prices.yaml`) | 0.00s | 0.0% | 0.0% |
| `elapsed_working_days` | 267 | 455 | unconfigured (`prices.yaml`) | 0.00s | 0.0% | 0.0% |
| `indian_fiscal_year` | 257 | 240 | unconfigured (`prices.yaml`) | 0.00s | 0.0% | 0.0% |
| `is_business_day` | 213 | 83 | unconfigured (`prices.yaml`) | 0.00s | 0.0% | 0.0% |
| `iso_week_number` | 243 | 84 | unconfigured (`prices.yaml`) | 0.00s | 0.0% | 0.0% |
| `last_day_of_month` | 103 | 42 | unconfigured (`prices.yaml`) | 0.00s | 0.0% | 0.0% |
| `medicine_reminder_times` | 307 | 367 | unconfigured (`prices.yaml`) | 0.00s | 0.0% | 0.0% |
| `midnight_rollover_ist` | 119 | 109 | unconfigured (`prices.yaml`) | 0.00s | 0.0% | 0.0% |
| `next_weekday` | 111 | 102 | unconfigured (`prices.yaml`) | 0.00s | 0.0% | 0.0% |
| `quarter_of_year` | 92 | 57 | unconfigured (`prices.yaml`) | 0.00s | 0.0% | 0.0% |
| `session_expiry` | 102 | 61 | unconfigured (`prices.yaml`) | 0.00s | 0.0% | 0.0% |
| `subscription_renewal` | 123 | 242 | unconfigured (`prices.yaml`) | 0.00s | 0.0% | 0.0% |
| `trial_expiry` | 110 | 54 | unconfigured (`prices.yaml`) | 0.00s | 0.0% | 0.0% |
| `unix_timestamp_2038` | 127 | 30 | unconfigured (`prices.yaml`) | 0.00s | 0.0% | 0.0% |

> **Note:** Python only. A clean result means no failure was found under the tested dates, time zones, and oracles — not a guarantee of correctness or safety.
