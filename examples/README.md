# Constructed Scenarios (`examples/`)

> **Important:** Every scenario in this folder is a **constructed example** built to illustrate how Expiry Date detects date and time-zone bugs—**not a real production incident**. The failure outputs shown in each file were produced by running the buggy Python code through Expiry Date's oracles.

## Scenarios

1. [subscription_renewal.md](subscription_renewal.md) — Monthly subscription renewal crashes on `2027-01-31` (`ValueError: day is out of range for month`) and diverges across time zones on `2028-02-29T23:30:00+00:00`.
2. [exam_deadline_reminder.md](exam_deadline_reminder.md) — Student exam deadline countdown returns negative days (`-1`) after the deadline passes and gives different countdowns in `UTC` vs `Asia/Kolkata` on `2028-02-29T23:30:00+00:00`.
3. [medicine_reminder.md](medicine_reminder.md) — Medication dose scheduler adds hours to naive local time across the US spring-forward DST transition (`2028-03-12`), emitting a nonexistent `02:00` local time and shifting subsequent doses by 1 hour.
