# Module 8 lab kit: SQL joins and reconciliation

Needs the squad repository at the end of Module 7 (schema.py, two migrations, load.py),
Python 3.10 or newer and uv. Works on SQLite (default) and PostgreSQL through DATABASE_URL.

| Path | Used in | What it is |
| --- | --- | --- |
| demo/joins_demo.sql | Live demos 1-3 (invoice) | Every demo statement |
| demo/fuzzy_demo.py | Live demo 3 (invoice) | Name similarity, raw and normalised |
| day4-recon/<app>/starter/data/<source>.csv | Lab | The second source: 32 rows, some messy |
| day4-recon/<app>/starter/src/app/schema.py | Lab | Module 7's schema plus the <source> table and its index |
| day4-recon/<app>/starter/src/app/load_sources.py | Lab | Loads the source file as it arrived |
| day4-recon/<app>/starter/src/app/sql.py | Demos, lab | uv run python -m app.sql "<SQL>" against DATABASE_URL |
| day4-recon/<app>/starter/src/app/reconcile.py | Lab | Builds the exception report (TODO 6) |
| day4-recon/<app>/starter/sql/recon/r1-r6 | Lab | Six questions, each with a TODO |
| day4-recon/<app>/starter/check_recon.py | Lab | Self-checker: seven PASS/TODO lines |
| day4-recon/<app>/solution/ | Facilitator | Answers, finished reconcile.py, an example migration |

<app> is invoice, ticket, stock or contract; <source> is payments, worklogs, counts or billings.

## Quick start (Driver)

    git switch -c feature/reconcile
    KIT=path/to/module8-lab-kit/day4-recon/<app>/starter
    cp $KIT/src/app/*.py src/app/
    cp $KIT/data/*.csv data/
    mkdir -p sql && cp -r $KIT/sql/recon sql/
    cp $KIT/check_recon.py .
    uv run alembic revision --autogenerate -m "add <source>"
    uv run alembic upgrade head
    uv run python -m app.load_sources
    uv run python check_recon.py
