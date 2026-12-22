# Runbook: the squad API

Each alert in deploy/observability/alerts.yml points here (runbook_url). Write what a person woken at 3 a.m. should do.
Every section needs: Symptoms, First checks (commands), Fixes, Escalate. Check:  uv run python tools/runbook_lint.py

## high-error-rate

- Symptoms: more than 5% of requests answer 5xx; users see errors when they load or save records
- First checks: `uv run python tools/release.py status` (was there a release?); `curl -s localhost:8080/metrics | grep 'status="5'` (which routes?); `docker compose -f compose.yaml -f compose.staging.yaml -f compose.release.yaml --profile release logs --no-log-prefix api api-green | uv run python tools/logq.py - --where level=ERROR --show request_id,exc --limit 3` (what error?)
- Fixes: a release just went out: `uv run python tools/release.py rollback`; "permission denied": run the database roles job again (`docker compose -f compose.yaml -f compose.staging.yaml run --rm --no-deps migrate python -m app.db_roles`); a copy is down: start it (`docker compose ... start api-green`) and check its health
- Escalate: still above 5% after 15 minutes, or any sign of data loss: page the squad lead, and post in the incident channel every 15 minutes

## slow-requests

- Symptoms: the slowest 5% of requests take more than 0.5 s for 10 minutes; pages feel slow, no errors
- First checks: `curl -s localhost:8080/metrics | grep http_request_duration_seconds_count` (which route is busy?); `... logs --no-log-prefix api | uv run python tools/logq.py - --where route=/api/v1/... --show ts,duration_ms` (slow since when?); `docker stats --no-stream` (CPU, memory)
- Fixes: a release just went out: roll it back; one slow route: look at its query and indexes (Module 7); too much traffic: add a copy (the cloud: scale out)
- Escalate: ticket for the squad the next working day; page only if it turns into errors

## rollback-release

- Symptoms: errors or slowness start right after a release; tools/release.py status shows a new image live
- First checks: `uv run python tools/release.py status`; `curl -si localhost:8080/health | grep -i x-served-by`
- Fixes: `uv run python tools/release.py rollback`, then check the old copy serves 100% and `uv run python tools/incident.py verify` (or the smoke test) passes; keep the bad copy for the postmortem
- Escalate: the rollback itself fails: page the squad lead; do not deploy anything new until the cause is known

## restore-data

- Symptoms: records are missing or wrong, but nothing errors; counts in the app are lower than yesterday
- First checks: `uv run python tools/backup.py restore backups/<last good>.dump` then `uv run python tools/backup.py verify` (which tables differ?); compare the list total with yesterday's; find when it started in the logs
- Fixes: stop writes if possible; `uv run python tools/backup.py recover <table> backups/<last good>.dump` (puts back only the missing rows); verify the counts; tell users what was lost between the backup and the problem (the RPO)
- Escalate: always: data loss is a page for the squad lead and the data owner, whatever the time
