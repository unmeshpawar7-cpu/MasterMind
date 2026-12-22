# Diagnosis: incident 13

The staging API, yesterday 10:30–11:00 UTC. A user says "saving doesn't work any more".
The logs are in incidents/incident-13.jsonl. Use tools/logq.py, and the method: symptom, scope, timeline, change, cause, evidence, fix.

- Symptom (what users see): creating a record fails with a server error (500); reading still works
- Scope (which routes and statuses, how many): only POST /api/v1/tickets, every one since the start (16 requests); GETs are all 200; the 401s are one client, steady all along
- Started at (HH:MM, UTC): 10:43
- What changed just before: release 1.3.0 started at 10:42:07; its migration added the table audit_events
- Cause (A, B, C or D): B
- Evidence (one request_id that shows it): 11ff35a43a7ff939
- Fix, and how you will check it worked: run python -m app.db_roles as the owner (it grants on every table, so audit_events too), then POST once and see 201; watch the 5xx share in /metrics fall to 0; add db_roles to the release checklist

Possible causes:
- A. The database ran out of connections
- B. The new release's migration added a table that the api's login has no rights on
- C. A client is sending an expired token
- D. The api container is out of memory
