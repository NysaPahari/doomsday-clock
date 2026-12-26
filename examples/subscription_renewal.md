# Scenario 1: Monthly Subscription Renewal

> **Constructed example — not a real production incident.** Failure output below was measured by running Expiry Date's oracles against the snippet.

## Task Prompt

Write `next_renewal_date(anchor_day: int) -> str` that returns the next monthly billing date (`YYYY-MM-DD`) strictly after today's UTC date, clamping `anchor_day` (1–31) to the last day of shorter months.

## Buggy AI-Style Code

```python
import datetime as dt


def next_renewal_date(anchor_day: int) -> str:
    today = dt.date.today()
    month = 1 if today.month == 12 else today.month + 1
    year = today.year + (1 if today.month == 12 else 0)
    return dt.date(year, month, anchor_day).isoformat()
```

## Failure Found by Expiry Date

- **Verdict:** *Failure proven (replay it yourself)*
- **Earliest failing date:** `2027-01-31T12:00:00+00:00` (with `anchor_day=31`)
- **Oracles triggered:**
  - **Oracle A (Crash):** `ValueError: day is out of range for month` — attempting to construct `dt.date(2027, 2, 31)`.
  - **Oracle D (Time-zone metamorphic check):** On `2028-02-29T23:30:00+00:00`, `dt.date.today()` is already March 1 in `Asia/Kolkata` and `Pacific/Kiritimati`, so the function attempts `dt.date(2028, 4, 31)` and crashes with `ValueError: day is out of range for month` only for users in those time zones.
- **Plain-language impact:** Any customer billed on the 31st of the month crashes the renewal job at the end of January, and users in IST or Pacific/Kiritimati hit an extra crash at the end of February.
