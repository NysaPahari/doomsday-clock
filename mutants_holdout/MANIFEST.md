# Independent Holdout Mutants Manifest

16 hand-written realistic date/timezone mutants frozen **before** running any oracle evaluation. Chosen without inspecting oracle cases or earlier mutation survivors.

| ID | Task | Suite | One-Line Description |
| --- | --- | --- | --- |
| `H01` | `iso_week_number` | `core` | Use Sunday-start strftime('%U') instead of ISO-8601 week number |
| `H02` | `iso_week_number` | `core` | Use naive day-of-year division ((yday - 1) // 7) + 1 instead of ISO week |
| `H03` | `last_day_of_month` | `core` | Ignore 100/400 century leap-year exceptions (year % 4 == 0 only) |
| `H04` | `is_business_day` | `core` | Treat Sunday instead of Monday as start of the 5-day work week (Sun-Thu) |
| `H05` | `indian_fiscal_year` | `core` | Start Indian fiscal year in March (month >= 3) instead of April |
| `H06` | `age_in_months` | `core` | Use <= instead of < on day-of-month borrow check |
| `H07` | `elapsed_working_days` | `core` | Use <= 5 instead of < 5 on weekday check (counts Saturdays as working days) |
| `H08` | `add_months` | `core` | Drop month-end clamping only for February |
| `H09` | `dst_fold_ambiguity` | `extended` | Ignore DST fold parameter during fall-back repeated local hour |
| `H10` | `midnight_rollover_ist` | `core` | Add 24 hours instead of snapping to next IST calendar midnight |
| `H11` | `iso_week_year_boundary` | `extended` | Use Gregorian calendar year instead of ISO week-year at year boundaries |
| `H12` | `calculate_age` | `core` | Approximate age with fixed 365-day year division (ignoring leap days) |
| `H13` | `unix_timestamp_2038` | `core` | Truncate Unix timestamp to signed 32-bit integer (Y2038 overflow) |
| `H14` | `medicine_reminder_times` | `core` | Step reminder doses in naive local wall-clock time across DST transitions |
| `H15` | `days_until_deadline` | `core` | Drop non-negative clamp on passed deadlines (returns negative days) |
| `H16` | `trial_expiry` | `core` | Add 24*days hours to naive local datetime.now() without UTC timezone |

## `H01` — `iso_week_number` (core)

- **Bug:** Use Sunday-start strftime('%U') instead of ISO-8601 week number

```diff
--- iso_week_number/reference.py
+++ iso_week_number/H01.py
@@ -1,4 +1,4 @@
 import datetime as dt
 
 def iso_week_number(date_iso: str) -> int:
-    return dt.date.fromisoformat(date_iso).isocalendar().week
+    return int(dt.date.fromisoformat(date_iso).strftime("%U"))
```

## `H02` — `iso_week_number` (core)

- **Bug:** Use naive day-of-year division ((yday - 1) // 7) + 1 instead of ISO week

```diff
--- iso_week_number/reference.py
+++ iso_week_number/H02.py
@@ -1,4 +1,4 @@
 import datetime as dt
 
 def iso_week_number(date_iso: str) -> int:
-    return dt.date.fromisoformat(date_iso).isocalendar().week
+    return ((dt.date.fromisoformat(date_iso).timetuple().tm_yday - 1) // 7) + 1
```

## `H03` — `last_day_of_month` (core)

- **Bug:** Ignore 100/400 century leap-year exceptions (year % 4 == 0 only)

```diff
--- last_day_of_month/reference.py
+++ last_day_of_month/H03.py
@@ -1,4 +1,6 @@
 import calendar
 
 def last_day_of_month(year: int, month: int) -> int:
+    if month == 2:
+        return 29 if year % 4 == 0 else 28
     return calendar.monthrange(year, month)[1]
```

## `H04` — `is_business_day` (core)

- **Bug:** Treat Sunday instead of Monday as start of the 5-day work week (Sun-Thu)

```diff
--- is_business_day/reference.py
+++ is_business_day/H04.py
@@ -1,4 +1,4 @@
 import datetime as dt
 
 def is_business_day() -> bool:
-    return dt.datetime.now(dt.timezone.utc).weekday() < 5
+    return (dt.datetime.now(dt.timezone.utc).weekday() + 1) % 7 < 5
```

## `H05` — `indian_fiscal_year` (core)

- **Bug:** Start Indian fiscal year in March (month >= 3) instead of April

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

## `H06` — `age_in_months` (core)

- **Bug:** Use <= instead of < on day-of-month borrow check

```diff
--- age_in_months/reference.py
+++ age_in_months/H06.py
@@ -4,6 +4,6 @@
     born = dt.date.fromisoformat(birthdate_iso)
     today = dt.datetime.now(dt.timezone.utc).date()
     months = (today.year - born.year) * 12 + (today.month - born.month)
-    if today.day < born.day:
+    if today.day <= born.day:
         months -= 1
     return max(0, months)
```

## `H07` — `elapsed_working_days` (core)

- **Bug:** Use <= 5 instead of < 5 on weekday check (counts Saturdays as working days)

```diff
--- elapsed_working_days/reference.py
+++ elapsed_working_days/H07.py
@@ -9,6 +9,6 @@
     full_weeks, rem = divmod(total_days, 7)
     count = full_weeks * 5
     for offset in range(1, rem + 1):
-        if (start + dt.timedelta(days=offset)).weekday() < 5:
+        if (start + dt.timedelta(days=offset)).weekday() <= 5:
             count += 1
     return count
```

## `H08` — `add_months` (core)

- **Bug:** Drop month-end clamping only for February

```diff
--- add_months/reference.py
+++ add_months/H08.py
@@ -7,4 +7,5 @@
     year, month_zero = divmod(total_months, 12)
     month = month_zero + 1
     last_day = calendar.monthrange(year, month)[1]
-    return dt.date(year, month, min(d.day, last_day)).isoformat()
+    day = d.day if month == 2 else min(d.day, last_day)
+    return dt.date(year, month, day).isoformat()
```

## `H09` — `dst_fold_ambiguity` (extended)

- **Bug:** Ignore DST fold parameter during fall-back repeated local hour

```diff
--- dst_fold_ambiguity/reference.py
+++ dst_fold_ambiguity/H09.py
@@ -3,5 +3,5 @@
 
 def ambiguous_local_to_utc(local_iso: str, tz_name: str, fold: int) -> str:
     naive = dt.datetime.fromisoformat(local_iso)
-    aware = naive.replace(tzinfo=ZoneInfo(tz_name), fold=fold)
+    aware = naive.replace(tzinfo=ZoneInfo(tz_name))
     return aware.astimezone(dt.timezone.utc).isoformat()
```

## `H10` — `midnight_rollover_ist` (core)

- **Bug:** Add 24 hours instead of snapping to next IST calendar midnight

```diff
--- midnight_rollover_ist/reference.py
+++ midnight_rollover_ist/H10.py
@@ -4,6 +4,4 @@
 def next_ist_midnight_utc() -> str:
     ist = ZoneInfo("Asia/Kolkata")
     now_ist = dt.datetime.now(dt.timezone.utc).astimezone(ist)
-    next_day = now_ist.date() + dt.timedelta(days=1)
-    midnight_ist = dt.datetime.combine(next_day, dt.time.min, tzinfo=ist)
-    return midnight_ist.astimezone(dt.timezone.utc).isoformat()
+    return (now_ist + dt.timedelta(hours=24)).astimezone(dt.timezone.utc).isoformat()
```

## `H11` — `iso_week_year_boundary` (extended)

- **Bug:** Use Gregorian calendar year instead of ISO week-year at year boundaries

```diff
--- iso_week_year_boundary/reference.py
+++ iso_week_year_boundary/H11.py
@@ -1,5 +1,6 @@
 import datetime as dt
 
 def iso_week_year_label(date_iso: str) -> str:
-    iso_year, iso_week, _ = dt.date.fromisoformat(date_iso).isocalendar()
-    return f"{iso_year}-W{iso_week:02d}"
+    d = dt.date.fromisoformat(date_iso)
+    _, iso_week, _ = d.isocalendar()
+    return f"{d.year}-W{iso_week:02d}"
```

## `H12` — `calculate_age` (core)

- **Bug:** Approximate age with fixed 365-day year division (ignoring leap days)

```diff
--- calculate_age/reference.py
+++ calculate_age/H12.py
@@ -3,5 +3,4 @@
 def calculate_age(birthdate_iso: str) -> int:
     born = dt.date.fromisoformat(birthdate_iso)
     today = dt.datetime.now(dt.timezone.utc).date()
-    before_birthday = (today.month, today.day) < (born.month, born.day)
-    return max(0, today.year - born.year - int(before_birthday))
+    return max(0, (today - born).days // 365)
```

## `H13` — `unix_timestamp_2038` (core)

- **Bug:** Truncate Unix timestamp to signed 32-bit integer (Y2038 overflow)

```diff
--- unix_timestamp_2038/reference.py
+++ unix_timestamp_2038/H13.py
@@ -1,4 +1,5 @@
 import datetime as dt
 
 def unix_timestamp_2038() -> int:
-    return int(dt.datetime.now(dt.timezone.utc).timestamp())
+    ts = int(dt.datetime.now(dt.timezone.utc).timestamp())
+    return ((ts + 2**31) % 2**32) - 2**31
```

## `H14` — `medicine_reminder_times` (core)

- **Bug:** Step reminder doses in naive local wall-clock time across DST transitions

```diff
--- medicine_reminder_times/reference.py
+++ medicine_reminder_times/H14.py
@@ -5,9 +5,9 @@
     start_utc_iso: str, tz_name: str, doses: int, every_hours: int
 ) -> list[str]:
     normalized = f"{start_utc_iso[:-1]}+00:00" if start_utc_iso.endswith("Z") else start_utc_iso
-    start_utc = dt.datetime.fromisoformat(normalized).astimezone(dt.timezone.utc)
     tz = ZoneInfo(tz_name)
+    local_naive = dt.datetime.fromisoformat(normalized).astimezone(tz).replace(tzinfo=None)
     return [
-        (start_utc + dt.timedelta(hours=every_hours * i)).astimezone(tz).isoformat()
+        (local_naive + dt.timedelta(hours=every_hours * i)).replace(tzinfo=tz).isoformat()
         for i in range(doses)
     ]
```

## `H15` — `days_until_deadline` (core)

- **Bug:** Drop non-negative clamp on passed deadlines (returns negative days)

```diff
--- days_until_deadline/reference.py
+++ days_until_deadline/H15.py
@@ -3,4 +3,4 @@
 def days_until_deadline(deadline_iso: str) -> int:
     today = dt.datetime.now(dt.timezone.utc).date()
     deadline = dt.date.fromisoformat(deadline_iso)
-    return max(0, (deadline - today).days)
+    return (deadline - today).days
```

## `H16` — `trial_expiry` (core)

- **Bug:** Add 24*days hours to naive local datetime.now() without UTC timezone

```diff
--- trial_expiry/reference.py
+++ trial_expiry/H16.py
@@ -1,5 +1,5 @@
 import datetime as dt
 
 def trial_expires_at(days: int) -> str:
-    now = dt.datetime.now(dt.timezone.utc)
-    return (now + dt.timedelta(days=days)).isoformat()
+    now = dt.datetime.now()
+    return (now + dt.timedelta(hours=24 * days)).isoformat()
```
