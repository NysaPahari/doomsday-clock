"""Built-in buggy `add_months` demo example and offline replay cache metadata."""

from __future__ import annotations

from pathlib import Path
from typing import Any

DEMO_CACHE_DIR = Path("demo_cache")
DEMO_MODEL_SPEC = "mock:demo-offline"

DEMO_TITLE = "Add Calendar Months (Buggy 30-day approximation)"
DEMO_DESCRIPTION = (
    "Add `months` calendar months to an ISO-8601 date (YYYY-MM-DD), clamping the day of month "
    "to the last valid day of the target month (buggy 30-day timedelta approximation)."
)
DEMO_ENTRYPOINT = "add_months"
DEMO_CODE = """import datetime as dt

def add_months(start_date: str = "2028-01-31", months: int = 1) -> str:
    d = dt.date.fromisoformat(start_date)
    return (d + dt.timedelta(days=30 * months)).isoformat()
"""

DEMO_FIXED_CODE = """import calendar
import datetime as dt

def add_months(start_date: str = "2028-01-31", months: int = 1) -> str:
    d = dt.date.fromisoformat(start_date)
    total_months = (d.year * 12 + (d.month - 1)) + months
    year, month_zero = divmod(total_months, 12)
    month = month_zero + 1
    last_day = calendar.monthrange(year, month)[1]
    return dt.date(year, month, min(d.day, last_day)).isoformat()
"""

DEMO_ARGS: list[Any] = ["2028-01-31", 1]
DEMO_INVARIANTS: list[str] = ["valid_iso_date", "same_or_earlier_dom", "exact_month_offset"]
DEMO_RISKY_DATES: list[str] = [
    "2027-01-31T12:00:00+00:00",
    "2028-01-31T12:00:00+00:00",
    "2028-02-29T12:00:00+00:00",
    "2038-01-19T03:14:07+00:00",
]


def get_demo_payload() -> dict[str, Any]:
    """Return the built-in demo example payload for the web UI and API."""
    return {
        "title": DEMO_TITLE,
        "description": DEMO_DESCRIPTION,
        "entrypoint": DEMO_ENTRYPOINT,
        "code": DEMO_CODE,
        "args": list(DEMO_ARGS),
        "kwargs": {},
        "invariants": list(DEMO_INVARIANTS),
        "risky_dates": list(DEMO_RISKY_DATES),
        "tz_invariant": True,
    }
