# Incident notes: example (scenario 4)

Started (UTC): 09:30. Write as you go, with times. Finish within 35 minutes.

- Symptom (what users see): Half of the records are missing; no errors
- Scope (which routes and statuses, how many): the list total is 15, not 30, on every request; no errors anywhere
- Started at (HH:MM UTC) and how you know: 09:30, the first failing request in the logs and the user's report
- What changed just before: rows were deleted from the table; the backup had them
- Cause (A, B, C, D, E or F): D
- Evidence (a log line, request_id, command output): SELECT count(*) is 15; the backup before-incident has 30 rows in the table
- Fix (the commands you ran): uv run python tools/backup.py recover tickets backups/before-incident-NAME.dump; then tools/incident.py verify
- How you checked it was fixed: uv run python tools/incident.py verify: all checks ok, RESOLVED

## Timeline

- 09:30 incident started (user report)
- 09:34 scope found with logq and /metrics
- 09:41 cause found, evidence saved
- 09:44 fix applied
- 09:46 verified: RESOLVED

Possible causes:
- A. The api's database login lost a permission
- B. A release with a bad configuration is serving all traffic
- C. The router sends traffic to a copy that is not running
- D. Rows were deleted from the database
- E. The database is down
- F. A client is sending an expired token
