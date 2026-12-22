# Incident notes: example (scenario 3)

Started (UTC): 09:30. Write as you go, with times. Finish within 35 minutes.

- Symptom (what users see): About every other request fails
- Scope (which routes and statuses, how many): about half of all requests through the router answer 502; the rest are fine
- Started at (HH:MM UTC) and how you know: 09:30, the first failing request in the logs and the user's report
- What changed just before: the router was set to 50/50 while one copy was stopped
- Cause (A, B, C, D, E or F): C
- Evidence (a log line, request_id, command output): curl localhost:8080/router/status shows 50/50; docker compose ... ps shows one api copy exited; the 502 body says unreachable
- Fix (the commands you ran): docker compose -f compose.yaml -f compose.staging.yaml -f compose.release.yaml --profile release start <the stopped copy: api or api-green> (or set the traffic back to the running copy)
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
