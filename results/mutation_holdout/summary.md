# Independent Holdout Mutation Summary (`20261229T102044Z`)

- **Frozen manifest commit:** `dd2bdcd` (`mutants_holdout/MANIFEST.md`)
- **Execution environment:** Docker (`doomsday-clock-sandbox`, `TZ=UTC`)
- **Mutants evaluated:** 16
- **Killed:** 15
- **Survived:** 1
- **Kill rate (95% Wilson CI):** 93.8% (71.7%–98.9%)
- **Killed by oracle:** Oracle A: 1, Oracle B: 15, Oracle C: 5, Oracle D: 2

| ID | Task | Suite | Bug Description | Outcome | Killed By |
| --- | --- | --- | --- | --- | --- |
| `H01` | `iso_week_number` | `core` | Use Sunday-start strftime('%U') instead of ISO-8601 week number | **KILLED** | B, C |
| `H02` | `iso_week_number` | `core` | Use naive day-of-year division ((yday - 1) // 7) + 1 instead of ISO week | **KILLED** | B |
| `H03` | `last_day_of_month` | `core` | Ignore 100/400 century leap-year exceptions (year % 4 == 0 only) | **KILLED** | B |
| `H04` | `is_business_day` | `core` | Treat Sunday instead of Monday as start of the 5-day work week (Sun-Thu) | **KILLED** | B |
| `H05` | `indian_fiscal_year` | `core` | Start Indian fiscal year in March (month >= 3) instead of April | **SURVIVED** | — |
| `H06` | `age_in_months` | `core` | Use <= instead of < on day-of-month borrow check | **KILLED** | B |
| `H07` | `elapsed_working_days` | `core` | Use <= 5 instead of < 5 on weekday check (counts Saturdays as working days) | **KILLED** | B |
| `H08` | `add_months` | `core` | Drop month-end clamping only for February | **KILLED** | A, B, C, D |
| `H09` | `dst_fold_ambiguity` | `extended` | Ignore DST fold parameter during fall-back repeated local hour | **KILLED** | B |
| `H10` | `midnight_rollover_ist` | `core` | Add 24 hours instead of snapping to next IST calendar midnight | **KILLED** | B |
| `H11` | `iso_week_year_boundary` | `extended` | Use Gregorian calendar year instead of ISO week-year at year boundaries | **KILLED** | B |
| `H12` | `calculate_age` | `core` | Approximate age with fixed 365-day year division (ignoring leap days) | **KILLED** | B |
| `H13` | `unix_timestamp_2038` | `core` | Truncate Unix timestamp to signed 32-bit integer (Y2038 overflow) | **KILLED** | B, C |
| `H14` | `medicine_reminder_times` | `core` | Step reminder doses in naive local wall-clock time across DST transitions | **KILLED** | B |
| `H15` | `days_until_deadline` | `core` | Drop non-negative clamp on passed deadlines (returns negative days) | **KILLED** | B, C |
| `H16` | `trial_expiry` | `core` | Add 24*days hours to naive local datetime.now() without UTC timezone | **KILLED** | B, C, D |

## Survivors for Manual Classification

No cases, oracles, or tasks were modified in response. Classify each survivor below as `equivalent`, `real gap`, or `unsure`.

| ID | Task | Bug Description | My Classification (`equivalent` / `real gap` / `unsure`) |
| --- | --- | --- | --- |
| `H05` | `indian_fiscal_year` | Start Indian fiscal year in March (month >= 3) instead of April | |

### `H05` — `indian_fiscal_year`

- **Bug:** Start Indian fiscal year in March (month >= 3) instead of April
- **My classification:** 

```diff
--- indian_fiscal_year/reference.py
+++ indian_fiscal_year/H05.py
@@ -3,5 +3,5 @@
 
 def indian_fiscal_year() -> str:
     today_ist = dt.datetime.now(dt.timezone.utc).astimezone(ZoneInfo("Asia/Kolkata")).date()
-    start_year = today_ist.year if today_ist.month >= 4 else today_ist.year - 1
+    start_year = today_ist.year if today_ist.month >= 3 else today_ist.year - 1
     return f"FY{start_year}-{str(start_year + 1)[-2:]}"
```

