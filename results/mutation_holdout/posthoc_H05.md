# Post-Hoc Verification of Holdout Survivor `H05` (`indian_fiscal_year`)

> **Important:** **Post-hoc fix after seeing the holdout result; not part of the independent score.** The independent holdout score remains `15/16` (`93.8%`, 95% Wilson CI `71.7%–98.9%`) in `results/mutation_holdout/summary.md` (untouched).

- **Date:** 2026-12-29
- **Mutant:** `H05` (`indian_fiscal_year`, fiscal year starting in March `month >= 3` instead of April `month >= 4`, from frozen commit `dd2bdcd`)
- **Execution environment:** Docker (`doomsday-clock-sandbox`, `TZ=UTC`)
- **Validity check (`tests/test_tasks_validity.py -k indian_fiscal_year`):** PASS (reference passes all oracles; naive fails)

## Reference Outputs on Updated Cases (`tasks/indian_fiscal_year.yaml`)

| Case | Frozen Time (UTC) | Reference Expected | `H05` Outcome |
| --- | --- | --- | --- |
| `march_15_still_prev_fy` | `2028-03-15T12:00:00+00:00` | `FY2027-28` | **KILLED (Oracle B)** — got `FY2028-29` |
| `march_31_1200_utc_still_prev_fy` | `2028-03-31T12:00:00+00:00` | `FY2027-28` | **KILLED (Oracle B)** — got `FY2028-29` |
| `ist_april_1_utc_march_31_boundary` | `2028-03-31T19:00:00+00:00` | `FY2028-29` | PASS |
| `april_1_0000_utc_new_fy` | `2028-04-01T00:00:00+00:00` | `FY2028-29` | PASS |
| `leap_day_ist` | `2028-02-29T12:00:00+00:00` | `FY2027-28` | PASS |

## Result

- **Outcome:** **KILLED** (`Oracle B`)
- **Failing findings:**
  - `Oracle B | march_15_still_prev_fy @ 2028-03-15T12:00:00+00:00`: `Output mismatch: expected 'FY2027-28' (str), got 'FY2028-29' (str)`
  - `Oracle B | march_31_1200_utc_still_prev_fy @ 2028-03-31T12:00:00+00:00`: `Output mismatch: expected 'FY2027-28' (str), got 'FY2028-29' (str)`
