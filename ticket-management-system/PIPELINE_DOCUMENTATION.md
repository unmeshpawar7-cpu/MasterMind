# Pipeline documentation

How to run, watch and recover the ticket data pipeline (`app.etl`). The rules it applies are in
[DATA_CONTRACTS.md](DATA_CONTRACTS.md); how the code works is in [LOGIC.md](LOGIC.md#8-the-data-pipeline).

## 1. What it does

The pipeline takes one ticket feed (a CSV file, a JSON file, or an extract that `app.pull` landed from the
REST API) and loads it into the same `tickets` table the application works on. It records every run in
`pipeline_runs` and every row it sets aside in `pipeline_rejections`, with the rule the row broke.

```mermaid
flowchart LR
    S[Source file<br>csv / json / api extract] --> E[extract<br>read as text, keep a copy]
    E --> V[validate<br>clean, duplicates, contract,<br>business rules, quality gate]
    V -->|gate failed| B[(run blocked<br>nothing loaded)]
    V --> L[load<br>one transaction, retried]
    L --> R[reconcile<br>source vs tickets table]
    R --> OK[(run succeeded)]
    V -. rejected rows .-> RJ[(pipeline_rejections)]
    L -. changes .-> H[(ticket_activity)]
```

## 2. Commands

Run from the repository root with the database migrated (`uv run alembic upgrade head`).

| Command | What it does |
| --- | --- |
| `uv run python -m app.etl run data/inbox/tickets_2026-12-13.csv` | Run one CSV file |
| `uv run python -m app.etl run data/tickets.json` | Run a JSON file (a list of ticket objects, or a v1 API page with `items`) |
| `uv run python -m app.etl run data/landing/tickets_api.csv` | Run an API extract (files in a `landing` folder are kind `api`) |
| `uv run python -m app.etl run <file> --strict --as-of 2026-12-15T09:00:00` | Apply the full contract thresholds, measuring freshness at `--as-of` |
| `uv run python -m app.etl run <file> --force` | Process content that was already loaded (changes nothing if the data is the same) |
| `uv run python -m app.etl run <file> --fail-at load` | Practise a crash in one stage (`extract`, `validate`, `load`, `reconcile`) |
| `uv run python -m app.etl resume <run_id>` | Continue a failed run from its checkpoint |
| `uv run python -m app.etl runs` | The latest 20 runs |
| `uv run python -m app.etl show <run_id>` | One run: counts, log and the first 20 rejected rows |

Exit code 0 means succeeded or skipped; 1 means blocked, failed or not started (for example a missing file).

To fetch fresh API data first, use the course commands: `uv run python -m app.pull` lands new records in
`data/landing/tickets_api.csv` (it needs a running server, `API_BASE_URL` and `API_TOKEN` in `.env`).

The same runs can be started and watched in the web UI (**Pipeline**, admins only) or through the API
(`/api/v2/pipeline`, see [API_DOCUMENTATION.md](API_DOCUMENTATION.md#7-data-pipeline-apiv2pipeline)).
From the UI and the API only files in `data/inbox`, `data/landing`, `data/raw`, `data/api`, plus
`data/tickets.csv` and `data/tickets.json`, can be run.

## 3. Stages

| Stage | Input | Output | Checkpoint |
| --- | --- | --- | --- |
| extract | the source file | `data/stage/runs/run_<id>/raw.csv` (every value as text, plus `row_number`) | the file's SHA-256 must still match the one recorded when the run started |
| validate | `raw.csv` | `accepted.csv`, rows in `pipeline_rejections`, `metrics` on the run | rejections are replaced, never added twice, if the stage runs again |
| load | `accepted.csv` | inserted and updated tickets, history entries | one transaction, which also marks the stage done; nothing is written unless all of it is |
| reconcile | `accepted.csv` and the `tickets` table | `metrics.reconciliation` | read only |

After each stage the run's `completed_stages` is saved. A resumed run starts at the first stage not in that list.
The load writes `completed_stages` and its counts in the same transaction as the tickets, so a crash just after the
commit cannot make a resumed run load, or count, the same rows again.

Extract reads CSV and JSON as UTF-8 with or without a byte order mark (spreadsheet exports add one), and trims
spaces around column names.

## 4. Run statuses

| Status | Meaning | What to do |
| --- | --- | --- |
| `running` | in progress, or the process died before it could record a failure | if nothing is running, resume it. After `PIPELINE_STALE_MINUTES` (60) the run is listed in `stale_runs` and the Pipeline page shows a warning linking to it; its status is not changed |
| `succeeded` | every stage finished and the table matches the accepted rows | nothing |
| `blocked` | the quality gate failed; nothing was loaded | read `error` and the rejected rows; get a corrected file from the producer and run that |
| `failed` | a stage raised an error; see `failed_stage` and `error` | fix the cause, then `resume` |
| `skipped` | a succeeded run already loaded exactly this content | nothing; use `--force` to process it again |

## 5. What each run records

`pipeline_runs` holds, for every run: the run ID; the source kind, path and checksum; who started it (null for the
command line); `started_at` and `finished_at`; the status, the completed stages, the failed stage and the error;
the number of load attempts; and these counts:

| Count | Meaning |
| --- | --- |
| `records_read` | data rows in the source |
| `duplicates` | rows set aside as exact repeats or older versions of a ticket |
| `rejected` | rows that broke the contract or a business rule |
| `accepted` | rows that went on to the load |
| `inserted` / `updated` / `unchanged` | what the load did with the accepted rows |
| `failed` | accepted rows not loaded because the load failed (0 once the run succeeds) |

`metrics` holds the data-quality figures (row count, completeness per column, validity, uniqueness, freshness,
the threshold set used, the gate failures) and, after reconcile, the reconciliation result. `log` holds one
timestamped line per step.

## 6. Recovery

- **Transient database error during load** (for example `database is locked`): the load is retried up to 3 times,
  0.5 s then 1 s apart. Each attempt is a whole transaction, so a retry cannot double anything.
- **Any other failure**: the run is marked `failed` with the stage and the error. Fix the cause and run
  `uv run python -m app.etl resume <run_id>` (or **Resume from checkpoint** in the UI). Stages already finished are
  not repeated; the staged files in `data/stage/runs/run_<id>/` are reused.
- **The source file changed after the run started**: resume refuses at extract. Start a new run on the new file.
- **A crash during load** writes nothing (see `--fail-at load`): the tickets table is as it was before the run.
- **Two runs at once**: each load takes a lock first (PostgreSQL: a transaction advisory lock; SQLite: the
  database write lock), so the second load waits and then compares against the first one's result. Nothing is
  inserted or logged twice. On SQLite the wait is limited by the driver's 5 s busy timeout; after that the load
  fails with `database is locked` and is retried as above.
- **Rerunning the same file**: skipped. Rerunning with `--force` reports every row as `unchanged` and writes no
  history, because the load compares each row with the table before writing.

## 7. Housekeeping

`data/stage/` holds each run's checkpoint files and is ignored by Git. Delete the folders of finished runs when they
are no longer needed for investigation; the run record and its rejected rows stay in the database.

## 8. Relation to the course pipeline

`app.pipeline` (Module 12) is kept unchanged because its checker tests it: it upserts the API landing file day by
day with JSON checkpoint files in `state/`. `app.etl` reuses its upsert functions and adds the cleaning, contract,
quality gate, business rules, reconciliation and database run log from Modules 9 to 11, so feeds that reach the
ticket system are checked first.
