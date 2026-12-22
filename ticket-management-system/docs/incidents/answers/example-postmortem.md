# Postmortem: example (scenario 4, rows deleted)

Blameless: describe what happened and why the system allowed it, not who is to blame. Check: uv run python tools/postmortem_lint.py

## Summary

At 09:30 half of the records disappeared from staging. Nothing errored, so no alert fired; a user noticed. We restored the missing rows from the night's backup at 09:44 and lost no data, because nothing had been written since.

## Impact

Every user of staging saw 15 of 30 records for 16 minutes. Changes made in that time to the missing records would have been lost; there were none.

## Timeline (UTC)

- 09:30 a user reports that half of the records are missing
- 09:33 the list total is 15 on every request; no 5xx in /metrics
- 09:36 the table has 15 rows; the 02:00 backup has 30
- 09:41 backup.py recover puts back the 15 missing rows
- 09:44 incident.py verify: RESOLVED

## Root cause

A maintenance query deleted rows from the main table on the staging database. The owner login, which can delete, was used by hand, and no check compares the row count with the day before, so nothing alerted.

## What went well

- The night's backup existed, was restorable, and the recover command put back only the missing rows
- The runbook's restore-data section had the commands ready

## What went wrong

- No alert for missing data: only errors and latency are alerted
- The owner login is used for maintenance by hand

## Action items

| Action | Owner (a role) | Due |
| --- | --- | --- |
| Add a daily row-count check per table with an alert on a drop of 10% or more | Squad on-call | 2026-12-23 |
| Run maintenance queries only through reviewed scripts, not the owner login by hand | Squad lead | 2026-12-30 |
| Practise the restore-data runbook once a month | Squad on-call | 2027-01-15 |
