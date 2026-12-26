# Scenario 2: Exam Deadline Reminder

> **Constructed example — not a real production incident.** Failure output below was measured by running Expiry Date's oracles against the snippet (`tasks/days_until_deadline.yaml`).

## Task Prompt

Write `days_until_deadline(deadline_iso: str) -> int` returning the number of calendar days from today's UTC date until a student's exam submission `deadline_iso`, clamped at `0` if the deadline has already passed.

## Buggy AI-Style Code

```python
import datetime as dt


def days_until_deadline(deadline_iso: str) -> int:
    today = dt.date.today()
    deadline = dt.date.fromisoformat(deadline_iso)
    return (deadline - today).days
```

## Failure Found by Expiry Date

- **Verdict:** *Failure proven (replay it yourself)*
- **Earliest failing date:** `2027-06-30T20:00:00+00:00` (with `deadline_iso="2027-06-29"`)
- **Oracles triggered:**
  - **Oracle B (Differential):** `Output mismatch: expected 0 (int), got -1 (int)`.
  - **Oracle C (`non_negative` invariant):** `[non_negative] Expected non-negative number, got -1`.
  - **Oracle D (Time-zone metamorphic check):**
    - On `2027-06-30T20:00:00+00:00`: `Output varies across time zones: UTC=-1, Asia/Kolkata=-2, America/Los_Angeles=-1, Pacific/Kiritimati=-2`.
    - On `2028-02-29T23:30:00+00:00` (with `deadline_iso="2028-03-01"`): `Output varies across time zones: UTC=1, Asia/Kolkata=0, America/Los_Angeles=1, Pacific/Kiritimati=0`.
- **Plain-language impact:** Because the function uses local `dt.date.today()` and forgets to clamp negative values, students in `Asia/Kolkata` see "0 days left" while students in `UTC` or `America/Los_Angeles` still see "1 day left" at the exact same instant, and past deadlines display negative countdowns.
