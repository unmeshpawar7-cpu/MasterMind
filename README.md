# MasterMind
Team 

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
