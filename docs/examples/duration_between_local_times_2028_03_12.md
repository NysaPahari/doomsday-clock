# Example: DST Spring-Forward Bug on 2028-03-12 (`duration_between_local_times`)

> **Real model output from 2026-12-26** — captured in `results/runs/20261226T112251Z` from `gemini-3.5-flash-lite` (no reference solution leaked).

## The 3-Line Bug (Python PEP 495 Same-Zone Subtraction)

```python
start_dt = datetime.fromisoformat("2028-03-12T00:00:00").replace(
    tzinfo=ZoneInfo("America/Los_Angeles")
)
end_dt = datetime.fromisoformat("2028-03-13T00:00:00").replace(
    tzinfo=ZoneInfo("America/Los_Angeles")
)
int((end_dt - start_dt).total_seconds())  # returns 86400 instead of 82800 (23h DST day)
```

In Python, subtracting two timezone-aware `datetime` objects that share the same `ZoneInfo` instance performs **wall-clock arithmetic** (PEP 495), ignoring the 1-hour spring-forward DST jump on `2028-03-12` in `America/Los_Angeles`.

## Failing Case & Oracle Verdict

- **Task:** `duration_between_local_times` (`tasks/duration_between_local_times.yaml`)
- **Case:** `spring_forward_23h_day`
- **Frozen time:** `2028-03-12T08:00:00+00:00` (`tz: UTC`)
- **Arguments:** `["2028-03-12T00:00:00", "2028-03-13T00:00:00", "America/Los_Angeles"]`
- **Expected:** `82800` (`int`, 23 real elapsed hours)
- **Actual (`gemini-3.5-flash-lite`):** `86400` (`int`, off by +3,600 seconds)
- **Flagged by:** **Oracle B** (differential vs reference solution)

## Model's Repair Attempt (Failed)

When asked to fix the failing code without seeing the reference solution, `gemini-3.5-flash-lite` added `fold=0` to `.replace(tzinfo=tz, fold=0)` while keeping `end_dt - start_dt` in the same `ZoneInfo`. It failed both original DST cases (`86400` vs `82800` / `90000`) and all 3 held-out cases (`86400` vs `82800`).

## Verified Fix

Convert both aware timestamps to UTC before subtracting:

```python
from datetime import timezone

return int((end_dt.astimezone(timezone.utc) - start_dt.astimezone(timezone.utc)).total_seconds())
```

Verified inside the Docker sandbox (`doomsday-clock-sandbox`): passes Oracles A, B, C, and D on both original DST cases (`82800` and `90000`) and all 3 held-out dates with 0 warnings.

## Replay

Reproduce this exact benchmark result offline from the tracked cache:

```bash
LLM_MODE=replay make reproduce
```
