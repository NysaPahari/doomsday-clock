# Mutation Testing Survivors (`20261227T094512Z`)

Total survivors awaiting manual review: **18** (no survivor has been auto-excluded or deleted).

| Mutant ID | Task | Operator | Description | My Classification |
| --- | --- | --- | --- | --- |
| `age_in_months_m03` | `age_in_months` | `utcnow_or_local_date` | Replace datetime.now(tz) with utcnow() | EQUIVALENT |
| `calculate_age_m03` | `calculate_age` | `utcnow_or_local_date` | Replace datetime.now(tz) with utcnow() | EQUIVALENT |
| `countdown_to_event_m01` | `countdown_to_event` | `numeric_const_shift` | Change constant 1 to 2 | REAL GAP |
| `countdown_to_event_m02` | `countdown_to_event` | `naive_datetime` | Drop .astimezone(...) conversion | EQUIVALENT |
| `days_until_deadline_m03` | `days_until_deadline` | `utcnow_or_local_date` | Replace datetime.now(tz) with utcnow() | EQUIVALENT |
| `duration_between_local_times_m01` | `duration_between_local_times` | `naive_datetime` | Drop .astimezone(...) conversion | EQUIVALENT |
| `duration_between_local_times_m02` | `duration_between_local_times` | `naive_datetime` | Drop .astimezone(...) conversion | EQUIVALENT |
| `elapsed_working_days_m03` | `elapsed_working_days` | `utcnow_or_local_date` | Replace datetime.now(tz) with utcnow() | EQUIVALENT |
| `indian_fiscal_year_m03` | `indian_fiscal_year` | `naive_datetime` | Drop tz from datetime.now(tz) -> naive now() | EQUIVALENT |
| `is_business_day_m02` | `is_business_day` | `utcnow_or_local_date` | Replace datetime.now(tz) with utcnow() | EQUIVALENT |
| `medicine_reminder_times_m01` | `medicine_reminder_times` | `numeric_const_shift` | Change constant 1 to 2 | REAL GAP |
| `medicine_reminder_times_m02` | `medicine_reminder_times` | `naive_datetime` | Drop .astimezone(...) conversion | EQUIVALENT |
| `midnight_rollover_ist_m02` | `midnight_rollover_ist` | `naive_datetime` | Drop tz from datetime.now(tz) -> naive now() | EQUIVALENT |
| `next_weekday_m01` | `next_weekday` | `utcnow_or_local_date` | Replace UTC .date() with host-local dt.date.today() | REAL GAP |
| `next_weekday_m02` | `next_weekday` | `naive_datetime` | Drop tz from datetime.now(tz) -> naive now() | REAL GAP |
| `next_weekday_m03` | `next_weekday` | `utcnow_or_local_date` | Replace datetime.now(tz) with utcnow() | EQUIVALENT |
| `quarter_of_year_m03` | `quarter_of_year` | `numeric_const_shift` | Change constant 1 to 2 | REAL GAP |
| `unix_timestamp_2038_m01` | `unix_timestamp_2038` | `naive_datetime` | Drop tz from datetime.now(tz) -> naive now() | EQUIVALENT |

## `age_in_months_m03` (`age_in_months` — `utcnow_or_local_date`)

- **Description:** Replace datetime.now(tz) with utcnow()
- **My classification:** 

```diff
--- age_in_months/reference.py
+++ age_in_months/age_in_months_m03.py
@@ -2,7 +2,7 @@
 
 def age_in_months(birthdate_iso: str) -> int:
     born = dt.date.fromisoformat(birthdate_iso)
-    today = dt.datetime.now(dt.timezone.utc).date()
+    today = dt.datetime.utcnow().date()
     months = (today.year - born.year) * 12 + (today.month - born.month)
     if today.day < born.day:
         months -= 1
```

## `calculate_age_m03` (`calculate_age` — `utcnow_or_local_date`)

- **Description:** Replace datetime.now(tz) with utcnow()
- **My classification:** 

```diff
--- calculate_age/reference.py
+++ calculate_age/calculate_age_m03.py
@@ -2,6 +2,6 @@
 
 def calculate_age(birthdate_iso: str) -> int:
     born = dt.date.fromisoformat(birthdate_iso)
-    today = dt.datetime.now(dt.timezone.utc).date()
+    today = dt.datetime.utcnow().date()
     before_birthday = (today.month, today.day) < (born.month, born.day)
     return max(0, today.year - born.year - int(before_birthday))
```

## `countdown_to_event_m01` (`countdown_to_event` — `numeric_const_shift`)

- **Description:** Change constant 1 to 2
- **My classification:** 

```diff
--- countdown_to_event/reference.py
+++ countdown_to_event/countdown_to_event_m01.py
@@ -1,7 +1,7 @@
 import datetime as dt
 
 def countdown_to_event(event_utc_iso: str) -> dict:
-    normalized = f'{event_utc_iso[:-1]}+00:00' if event_utc_iso.endswith('Z') else event_utc_iso
+    normalized = f'{event_utc_iso[:-2]}+00:00' if event_utc_iso.endswith('Z') else event_utc_iso
     event = dt.datetime.fromisoformat(normalized).astimezone(dt.timezone.utc)
     now = dt.datetime.now(dt.timezone.utc)
     total_seconds = max(0, int((event - now).total_seconds()))
```

## `countdown_to_event_m02` (`countdown_to_event` — `naive_datetime`)

- **Description:** Drop .astimezone(...) conversion
- **My classification:** 

```diff
--- countdown_to_event/reference.py
+++ countdown_to_event/countdown_to_event_m02.py
@@ -2,7 +2,7 @@
 
 def countdown_to_event(event_utc_iso: str) -> dict:
     normalized = f'{event_utc_iso[:-1]}+00:00' if event_utc_iso.endswith('Z') else event_utc_iso
-    event = dt.datetime.fromisoformat(normalized).astimezone(dt.timezone.utc)
+    event = dt.datetime.fromisoformat(normalized)
     now = dt.datetime.now(dt.timezone.utc)
     total_seconds = max(0, int((event - now).total_seconds()))
     days, rem = divmod(total_seconds, 86400)
```

## `days_until_deadline_m03` (`days_until_deadline` — `utcnow_or_local_date`)

- **Description:** Replace datetime.now(tz) with utcnow()
- **My classification:** 

```diff
--- days_until_deadline/reference.py
+++ days_until_deadline/days_until_deadline_m03.py
@@ -1,6 +1,6 @@
 import datetime as dt
 
 def days_until_deadline(deadline_iso: str) -> int:
-    today = dt.datetime.now(dt.timezone.utc).date()
+    today = dt.datetime.utcnow().date()
     deadline = dt.date.fromisoformat(deadline_iso)
     return max(0, (deadline - today).days)
```

## `duration_between_local_times_m01` (`duration_between_local_times` — `naive_datetime`)

- **Description:** Drop .astimezone(...) conversion
- **My classification:** 

```diff
--- duration_between_local_times/reference.py
+++ duration_between_local_times/duration_between_local_times_m01.py
@@ -3,6 +3,6 @@
 
 def duration_between_local_times(start_local_iso: str, end_local_iso: str, tz_name: str) -> int:
     tz = ZoneInfo(tz_name)
-    start_utc = dt.datetime.fromisoformat(start_local_iso).replace(tzinfo=tz).astimezone(dt.timezone.utc)
+    start_utc = dt.datetime.fromisoformat(start_local_iso).replace(tzinfo=tz)
     end_utc = dt.datetime.fromisoformat(end_local_iso).replace(tzinfo=tz).astimezone(dt.timezone.utc)
     return int((end_utc - start_utc).total_seconds())
```

## `duration_between_local_times_m02` (`duration_between_local_times` — `naive_datetime`)

- **Description:** Drop .astimezone(...) conversion
- **My classification:** 

```diff
--- duration_between_local_times/reference.py
+++ duration_between_local_times/duration_between_local_times_m02.py
@@ -4,5 +4,5 @@
 def duration_between_local_times(start_local_iso: str, end_local_iso: str, tz_name: str) -> int:
     tz = ZoneInfo(tz_name)
     start_utc = dt.datetime.fromisoformat(start_local_iso).replace(tzinfo=tz).astimezone(dt.timezone.utc)
-    end_utc = dt.datetime.fromisoformat(end_local_iso).replace(tzinfo=tz).astimezone(dt.timezone.utc)
+    end_utc = dt.datetime.fromisoformat(end_local_iso).replace(tzinfo=tz)
     return int((end_utc - start_utc).total_seconds())
```

## `elapsed_working_days_m03` (`elapsed_working_days` — `utcnow_or_local_date`)

- **Description:** Replace datetime.now(tz) with utcnow()
- **My classification:** 

```diff
--- elapsed_working_days/reference.py
+++ elapsed_working_days/elapsed_working_days_m03.py
@@ -2,7 +2,7 @@
 
 def elapsed_working_days(start_iso: str) -> int:
     start = dt.date.fromisoformat(start_iso)
-    today = dt.datetime.now(dt.timezone.utc).date()
+    today = dt.datetime.utcnow().date()
     if today <= start:
         return 0
     total_days = (today - start).days
```

## `indian_fiscal_year_m03` (`indian_fiscal_year` — `naive_datetime`)

- **Description:** Drop tz from datetime.now(tz) -> naive now()
- **My classification:** 

```diff
--- indian_fiscal_year/reference.py
+++ indian_fiscal_year/indian_fiscal_year_m03.py
@@ -2,6 +2,6 @@
 from zoneinfo import ZoneInfo
 
 def indian_fiscal_year() -> str:
-    today_ist = dt.datetime.now(dt.timezone.utc).astimezone(ZoneInfo('Asia/Kolkata')).date()
+    today_ist = dt.datetime.now().astimezone(ZoneInfo('Asia/Kolkata')).date()
     start_year = today_ist.year if today_ist.month >= 4 else today_ist.year - 1
     return f'FY{start_year}-{str(start_year + 1)[-2:]}'
```

## `is_business_day_m02` (`is_business_day` — `utcnow_or_local_date`)

- **Description:** Replace datetime.now(tz) with utcnow()
- **My classification:** 

```diff
--- is_business_day/reference.py
+++ is_business_day/is_business_day_m02.py
@@ -1,4 +1,4 @@
 import datetime as dt
 
 def is_business_day() -> bool:
-    return dt.datetime.now(dt.timezone.utc).weekday() < 5+    return dt.datetime.utcnow().weekday() < 5
```

## `medicine_reminder_times_m01` (`medicine_reminder_times` — `numeric_const_shift`)

- **Description:** Change constant 1 to 2
- **My classification:** 

```diff
--- medicine_reminder_times/reference.py
+++ medicine_reminder_times/medicine_reminder_times_m01.py
@@ -2,7 +2,7 @@
 from zoneinfo import ZoneInfo
 
 def medicine_reminder_times(start_utc_iso: str, tz_name: str, doses: int, every_hours: int) -> list[str]:
-    normalized = f'{start_utc_iso[:-1]}+00:00' if start_utc_iso.endswith('Z') else start_utc_iso
+    normalized = f'{start_utc_iso[:-2]}+00:00' if start_utc_iso.endswith('Z') else start_utc_iso
     start_utc = dt.datetime.fromisoformat(normalized).astimezone(dt.timezone.utc)
     tz = ZoneInfo(tz_name)
     return [(start_utc + dt.timedelta(hours=every_hours * i)).astimezone(tz).isoformat() for i in range(doses)]
```

## `medicine_reminder_times_m02` (`medicine_reminder_times` — `naive_datetime`)

- **Description:** Drop .astimezone(...) conversion
- **My classification:** 

```diff
--- medicine_reminder_times/reference.py
+++ medicine_reminder_times/medicine_reminder_times_m02.py
@@ -3,6 +3,6 @@
 
 def medicine_reminder_times(start_utc_iso: str, tz_name: str, doses: int, every_hours: int) -> list[str]:
     normalized = f'{start_utc_iso[:-1]}+00:00' if start_utc_iso.endswith('Z') else start_utc_iso
-    start_utc = dt.datetime.fromisoformat(normalized).astimezone(dt.timezone.utc)
+    start_utc = dt.datetime.fromisoformat(normalized)
     tz = ZoneInfo(tz_name)
     return [(start_utc + dt.timedelta(hours=every_hours * i)).astimezone(tz).isoformat() for i in range(doses)]
```

## `midnight_rollover_ist_m02` (`midnight_rollover_ist` — `naive_datetime`)

- **Description:** Drop tz from datetime.now(tz) -> naive now()
- **My classification:** 

```diff
--- midnight_rollover_ist/reference.py
+++ midnight_rollover_ist/midnight_rollover_ist_m02.py
@@ -3,7 +3,7 @@
 
 def next_ist_midnight_utc() -> str:
     ist = ZoneInfo('Asia/Kolkata')
-    now_ist = dt.datetime.now(dt.timezone.utc).astimezone(ist)
+    now_ist = dt.datetime.now().astimezone(ist)
     next_day = now_ist.date() + dt.timedelta(days=1)
     midnight_ist = dt.datetime.combine(next_day, dt.time.min, tzinfo=ist)
     return midnight_ist.astimezone(dt.timezone.utc).isoformat()
```

## `next_weekday_m01` (`next_weekday` — `utcnow_or_local_date`)

- **Description:** Replace UTC .date() with host-local dt.date.today()
- **My classification:** 

```diff
--- next_weekday/reference.py
+++ next_weekday/next_weekday_m01.py
@@ -1,6 +1,6 @@
 import datetime as dt
 
 def next_weekday(target_weekday: int) -> str:
-    today = dt.datetime.now(dt.timezone.utc).date()
+    today = dt.date.today()
     delta = (target_weekday - today.weekday()) % 7 or 7
     return (today + dt.timedelta(days=delta)).isoformat()
```

## `next_weekday_m02` (`next_weekday` — `naive_datetime`)

- **Description:** Drop tz from datetime.now(tz) -> naive now()
- **My classification:** 

```diff
--- next_weekday/reference.py
+++ next_weekday/next_weekday_m02.py
@@ -1,6 +1,6 @@
 import datetime as dt
 
 def next_weekday(target_weekday: int) -> str:
-    today = dt.datetime.now(dt.timezone.utc).date()
+    today = dt.datetime.now().date()
     delta = (target_weekday - today.weekday()) % 7 or 7
     return (today + dt.timedelta(days=delta)).isoformat()
```

## `next_weekday_m03` (`next_weekday` — `utcnow_or_local_date`)

- **Description:** Replace datetime.now(tz) with utcnow()
- **My classification:** 

```diff
--- next_weekday/reference.py
+++ next_weekday/next_weekday_m03.py
@@ -1,6 +1,6 @@
 import datetime as dt
 
 def next_weekday(target_weekday: int) -> str:
-    today = dt.datetime.now(dt.timezone.utc).date()
+    today = dt.datetime.utcnow().date()
     delta = (target_weekday - today.weekday()) % 7 or 7
     return (today + dt.timedelta(days=delta)).isoformat()
```

## `quarter_of_year_m03` (`quarter_of_year` — `numeric_const_shift`)

- **Description:** Change constant 1 to 2
- **My classification:** 

```diff
--- quarter_of_year/reference.py
+++ quarter_of_year/quarter_of_year_m03.py
@@ -2,4 +2,4 @@
 
 def quarter_of_year(date_iso: str) -> int:
     d = dt.date.fromisoformat(date_iso)
-    return (d.month - 1) // 3 + 1+    return (d.month - 2) // 3 + 1
```

## `unix_timestamp_2038_m01` (`unix_timestamp_2038` — `naive_datetime`)

- **Description:** Drop tz from datetime.now(tz) -> naive now()
- **My classification:** 

```diff
--- unix_timestamp_2038/reference.py
+++ unix_timestamp_2038/unix_timestamp_2038_m01.py
@@ -1,4 +1,4 @@
 import datetime as dt
 
 def unix_timestamp_2038() -> int:
-    return int(dt.datetime.now(dt.timezone.utc).timestamp())+    return int(dt.datetime.now().timestamp())
```
