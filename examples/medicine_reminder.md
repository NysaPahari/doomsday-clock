# Scenario 3: Medicine Reminder Schedule Across DST

> **Constructed example — not a real production incident.** Failure output below was measured by running Expiry Date's oracles against the snippet (`tasks/medicine_reminder_times.yaml`).

## Task Prompt

Write `medicine_reminder_times(start_utc_iso: str, tz_name: str, doses: int, every_hours: int) -> list[str]` returning `doses` ISO-8601 local timestamps in `tz_name` spaced by `every_hours` real elapsed hours starting at `start_utc_iso`.

## Buggy AI-Style Code

```python
import datetime as dt
from zoneinfo import ZoneInfo


def medicine_reminder_times(
    start_utc_iso: str, tz_name: str, doses: int, every_hours: int
) -> list[str]:
    normalized = f"{start_utc_iso[:-1]}+00:00" if start_utc_iso.endswith("Z") else start_utc_iso
    tz = ZoneInfo(tz_name)
    local_naive = dt.datetime.fromisoformat(normalized).astimezone(tz).replace(tzinfo=None)
    return [
        (local_naive + dt.timedelta(hours=every_hours * i)).replace(tzinfo=tz).isoformat()
        for i in range(doses)
    ]
```

## Failure Found by Expiry Date

- **Verdict:** *Failure proven (replay it yourself)*
- **Earliest failing date:** `2028-03-12T06:00:00+00:00` (US spring-forward DST in `America/Los_Angeles`, 4 doses every 4 hours)
- **Oracles triggered:**
  - **Oracle B (Differential) on `2028-03-12T06:00:00+00:00`:**
    - Expected: `['2028-03-11T22:00:00-08:00', '2028-03-12T03:00:00-07:00', '2028-03-12T07:00:00-07:00', '2028-03-12T11:00:00-07:00']`
    - Got: `['2028-03-11T22:00:00-08:00', '2028-03-12T02:00:00-08:00', '2028-03-12T06:00:00-07:00', '2028-03-12T10:00:00-07:00']`
  - **Oracle B (Differential) on `2028-11-05T06:00:00+00:00` (fall-back DST):**
    - Expected: `['2028-11-04T23:00:00-07:00', '2028-11-05T02:00:00-08:00', '2028-11-05T06:00:00-08:00', '2028-11-05T10:00:00-08:00']`
    - Got: `['2028-11-04T23:00:00-07:00', '2028-11-05T03:00:00-08:00', '2028-11-05T07:00:00-08:00', '2028-11-05T11:00:00-08:00']`
- **Plain-language impact:** Adding hours to naive local wall-clock time schedules a dose at a nonexistent `02:00` timestamp on spring-forward night and shifts every following dose 1 hour early (and 1 hour late on fall-back night).
