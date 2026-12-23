# MasterMind

Team MasterMind's project for the *Zero to Production* programme: a **support ticket management system**
built by following Modules 3 to 21, from Python basics to a deployed model and an LLM assistant.

| Folder | What is in it |
| --- | --- |
| [ticket-management-system/](ticket-management-system/) | The application: data pipeline, REST API, web UI, Streamlit UI, SLA-risk model and assistant |
| [presentation/](presentation/) | The competition deck (PowerPoint) |

## Start here

```bash
cd ticket-management-system
uv sync
uv run alembic upgrade head && uv run python -m app.load && uv run python -m app.seed   # database + demo data
uv run uvicorn app.api.main:app --port 8000                   # then open http://127.0.0.1:8000/app
```

Full setup, configuration, tests and the course checkers are in
[ticket-management-system/README.md](ticket-management-system/README.md). How every part works is in
[ticket-management-system/LOGIC.md](ticket-management-system/LOGIC.md).

# Root project (test-2)

Run the following commands from the repository root. The application above has its own instructions in [ticket-management-system](ticket-management-system/).

## Integrated ticket workflow (Modules 3-10)

Run from the repository root with Python 3.10+ and uv.

```powershell
uv run python -m app.pipeline
```

The bundled example uses the batch from 15 December 2026 and checks freshness
at 09:00 that day. For a new export, supply both input files. The freshness
check uses the current time unless you pass an ISO timestamp with `--as-of`.

```powershell
uv run python -m app.pipeline --file data/raw/new_batch.csv --worklogs data/worklogs.csv
```

Each run creates a separate folder in `reports/runs/`. The pipeline cleans
the export and checks the [ticket contract](contracts/tickets.md). Inspect
`dq_metrics.json` and `tickets_quarantine.csv` for rejected rows. If the
batch fails, the command exits with code 1 before creating a database.

On success, the validated tickets feed the summary, customer and monthly
reports, and a fresh SQLite database called `tickets.db`. The pipeline applies
all migrations, loads the worklogs, writes reconciliation issues to
`exceptions.csv`, and exports the six Module 6 queries as CSV files.
The summary counts only validated tickets. The command leaves both lab
databases and any configured DATABASE_URL target untouched.

Run `uv run pytest -q` to test the workflow and the individual components.

## Modules 11-13

Run the combined sample from the repository root.

```powershell
uv run python -m app.pipeline demo
```

Module 11 skips the resent inbox file and passes the three daily files through
the quality gate. Two local mock API snapshots supply incremental updates.
Module 12 applies them in date order to the run database and saves checkpoints
under the run folder. SQL exports, reconciliation and summaries use the updated
snapshot in `tickets_current.csv`. The original command without `demo` still
processes the Module 10 batch. No external API credentials are needed for the demo.

For ongoing daily imports, configure API_BASE_URL and API_TOKEN in the shell,
migrate the intended database, then run the following commands. Backfill writes
to the configured database. Replace the example dates with the import range.

```powershell
uv run alembic upgrade head
uv run python -m app.pull api
uv run python -m app.pipeline backfill --start 2026-12-14 --end 2026-12-16
uv run python -m app.pipeline status
```

Resume a failed day with `uv run python -m app.pipeline run --date 2026-12-16`.
Use `--force` to reprocess a completed day. These commands use the project
landing folder and checkpoints, separate from the isolated demo.

Run the Module 13 project review with `uv run python review_v02.py`.
The review and Module 12 checker use the fixed 57-row replay fixture in
`data/fixtures` so that pulling new data does not change the test cases.
The [SQL lab](gate2-sql/QUESTIONS.md) has blank participant files in
`answers/` and separate AI-generated study examples in `practice/`.
