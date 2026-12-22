# Incident notes: example (scenario 1)

Started (UTC): 09:30. Write as you go, with times. Finish within 35 minutes.

- Symptom (what users see): Changing a record fails (500); reading works
- Scope (which routes and statuses, how many): only PATCH on the records route; every change fails; reads and logins are fine
- Started at (HH:MM UTC) and how you know: 09:30, the first failing request in the logs and the user's report
- What changed just before: nothing was released; the api's login lost the right to change rows (UPDATE)
- Cause (A, B, C, D, E or F): A
- Evidence (a log line, request_id, command output): a PATCH request's log line: exc ends with psycopg.errors.InsufficientPrivilege: permission denied for table tickets
- Fix (the commands you ran): docker compose -f compose.yaml -f compose.staging.yaml run --rm --no-deps migrate python -m app.db_roles (grants the api's rights again)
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
