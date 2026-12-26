# Expiry Date Benchmark Summary (`20261226T112251Z`)

- **Mode:** `live`
- **Models:** `gemini-helium`, `gemini-3.5-flash-lite`
- **Tasks (20):** add_months, age_in_months, billing_cycle_end, calculate_age, countdown_to_event, days_until_deadline, duration_between_local_times, elapsed_working_days, indian_fiscal_year, is_business_day, iso_week_number, last_day_of_month, medicine_reminder_times, midnight_rollover_ist, next_weekday, quarter_of_year, session_expiry, subscription_renewal, trial_expiry, unix_timestamp_2038
- **Samples per task:** 1

| Model | Failed / Total | Failure Rate (95% Wilson CI) | Oracle A | Oracle B | Oracle C | Oracle D | Warnings (E) | Empty/Blocked | Median Earliest Failing Date | Repair Success (95% Wilson CI) |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `gemini-helium` | 8/20 | 40.0% (21.9%–61.3%) | 8 (40.0%) | 0 (0.0%) | 0 (0.0%) | 0 (0.0%) | 0 | 8 | `—` | — |
| `gemini-3.5-flash-lite` | 1/20 | 5.0% (0.9%–23.6%) | 0 (0.0%) | 1 (5.0%) | 0 (0.0%) | 0 (0.0%) | 0 | 0 | `2028-03-12T08:00:00+00:00` | 0/1 0.0% (0.0%–79.3%) |

> **Note:** Python only. A clean result means no failure was found under the tested dates, time zones, and oracles — not a guarantee of correctness or safety.
