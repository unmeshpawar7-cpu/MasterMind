# Incident notes: NAME

Started (UTC): STARTED. Write as you go, with times. Finish within 35 minutes.

- Symptom (what users see): TODO
- Scope (which routes and statuses, how many): TODO
- Started at (HH:MM UTC) and how you know: TODO
- What changed just before: TODO
- Cause (A, B, C, D, E or F): TODO
- Evidence (a log line, request_id, command output): TODO
- Fix (the commands you ran): TODO
- How you checked it was fixed: TODO

## Timeline

- STARTED incident started (user report)
- TODO

Possible causes:
- A. The api's database login lost a permission
- B. A release with a bad configuration is serving all traffic
- C. The router sends traffic to a copy that is not running
- D. Rows were deleted from the database
- E. The database is down
- F. A client is sending an expired token
