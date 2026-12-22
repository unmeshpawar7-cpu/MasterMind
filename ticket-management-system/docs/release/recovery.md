# Backup and recovery: the staging database

- Backups (how often, kept how long): nightly at 02:00 UTC with pg_dump, kept 14 days; in the cloud, the managed database's automatic backups with point-in-time recovery, kept 7 days
- Recovery point objective, RPO (the most data we accept losing): 24 hours for staging (one nightly backup); for production we ask for 15 minutes, which needs point-in-time recovery
- Recovery time objective, RTO (the longest we accept being down): 1 hour
- Last drill (date, UTC): 2026-12-16
- Measured: backup + restore + verify took (seconds): 4.0
- Result of the drill: passed; every table matched (row counts and checksums)

## Restore steps, in order

1. Stop writes: put the API in maintenance, or send traffic to a copy that is not affected.
2. Pick the backup: the last one before the problem started (that gap is the data we lose).
3. Restore it into a new database (app_restore), never over the broken one.
4. Verify: uv run python tools/backup.py verify (row counts and checksums).
5. Point the API at the restored database (DB_NAME), run the smoke test, then send traffic back.
6. Keep the broken database for the postmortem; delete it later.

## What this drill does not cover yet

- Point-in-time recovery between backups (the cloud database does this; practise it there).
- Restoring into another region, and the time a large database takes to restore.
