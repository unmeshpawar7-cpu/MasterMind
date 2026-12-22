# Incident notes: example (scenario 2)

Started (UTC): 09:30. Write as you go, with times. Finish within 35 minutes.

- Symptom (what users see): Nothing loads; /health is fine
- Scope (which routes and statuses, how many): every read and change through the router answers 500; /health answers 200
- Started at (HH:MM UTC) and how you know: 09:30, the first failing request in the logs and the user's report
- What changed just before: a copy with the wrong database password was made live with 100% of traffic
- Cause (A, B, C, D, E or F): B
- Evidence (a log line, request_id, command output): tools/release.py status shows the other color live with 100%; its logs: password authentication failed for user "app_rw"
- Fix (the commands you ran): uv run python tools/release.py rollback (all traffic back to the copy that worked); then rebuild the bad copy with the right secret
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
