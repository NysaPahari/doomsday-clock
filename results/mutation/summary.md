# Expiry Date Mutation Testing Summary (`20261227T094512Z`)

- **Tasks directory:** `tasks` (20 tasks)
- **Mutants generated:** 55
- **Killed:** 37
- **Survived:** 18
- **Overall kill rate (95% Wilson CI):** 67.3% (54.1%–78.2%)
- **Killed by oracle:** Oracle A: 6, Oracle B: 26, Oracle C: 16, Oracle D: 20

| Task | Generated | Killed | Survived | Kill Rate (95% Wilson CI) | Oracle A | Oracle B | Oracle C | Oracle D |
| --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: |
| `add_months` | 3 | 3 | 0 | 100.0% (43.9%–100.0%) | 0 | 3 | 3 | 0 |
| `age_in_months` | 3 | 2 | 1 | 66.7% (20.8%–93.8%) | 0 | 0 | 0 | 2 |
| `billing_cycle_end` | 3 | 3 | 0 | 100.0% (43.9%–100.0%) | 0 | 3 | 0 | 0 |
| `calculate_age` | 3 | 2 | 1 | 66.7% (20.8%–93.8%) | 0 | 0 | 0 | 2 |
| `countdown_to_event` | 3 | 1 | 2 | 33.3% (6.2%–79.2%) | 1 | 1 | 1 | 1 |
| `days_until_deadline` | 3 | 2 | 1 | 66.7% (20.8%–93.8%) | 0 | 0 | 0 | 2 |
| `duration_between_local_times` | 3 | 1 | 2 | 33.3% (6.2%–79.2%) | 1 | 1 | 1 | 1 |
| `elapsed_working_days` | 3 | 2 | 1 | 66.7% (20.8%–93.8%) | 0 | 0 | 0 | 2 |
| `indian_fiscal_year` | 3 | 2 | 1 | 66.7% (20.8%–93.8%) | 0 | 2 | 0 | 1 |
| `is_business_day` | 3 | 2 | 1 | 66.7% (20.8%–93.8%) | 0 | 1 | 0 | 1 |
| `iso_week_number` | 0 | 0 | 0 | 0.0% (0.0%–0.0%) | 0 | 0 | 0 | 0 |
| `last_day_of_month` | 2 | 2 | 0 | 100.0% (34.2%–100.0%) | 1 | 2 | 1 | 1 |
| `medicine_reminder_times` | 3 | 1 | 2 | 33.3% (6.2%–79.2%) | 0 | 1 | 0 | 0 |
| `midnight_rollover_ist` | 3 | 2 | 1 | 66.7% (20.8%–93.8%) | 0 | 1 | 0 | 1 |
| `next_weekday` | 3 | 0 | 3 | 0.0% (0.0%–56.1%) | 0 | 0 | 0 | 0 |
| `quarter_of_year` | 3 | 2 | 1 | 66.7% (20.8%–93.8%) | 0 | 2 | 2 | 0 |
| `session_expiry` | 3 | 3 | 0 | 100.0% (43.9%–100.0%) | 0 | 3 | 2 | 1 |
| `subscription_renewal` | 3 | 3 | 0 | 100.0% (43.9%–100.0%) | 3 | 3 | 3 | 3 |
| `trial_expiry` | 3 | 3 | 0 | 100.0% (43.9%–100.0%) | 0 | 3 | 3 | 1 |
| `unix_timestamp_2038` | 2 | 1 | 1 | 50.0% (9.4%–90.5%) | 0 | 0 | 0 | 1 |

> **Note:** Every survivor is listed untouched in `results/mutation/survivors.md` for manual classification (never auto-excluded).
