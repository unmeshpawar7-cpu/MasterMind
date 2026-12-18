# Module 12 lab kit: Rerunnable pipelines and recovery

Needs the squad repository at the end of Module 11 (with Module 7's schema, migrations and loader),
Python 3.10 or newer and uv. No new packages.

| Path | Used in | What it is |
| --- | --- | --- |
| demo/plain_insert.py | Live demo 1 (invoice) | A plain INSERT on a rerun, then the same row upserted twice |
| day6-pipeline/<app>/starter/data/landing/<plural>_api.csv | Lab, demos | Module 11's landing file: Day 5 pulled twice, Day 6's changes, and one same-morning correction (57 rows) |
| day6-pipeline/<app>/starter/src/app/pipeline.py | Lab | extract -> transform -> load -> report, with five TODOs |
| day6-pipeline/<app>/starter/check_pipeline.py | Lab | Self-checker: seven PASS/TODO lines (its own scratch database) |
| day6-pipeline/<app>/solution/ | Facilitator | Finished files |

<app> is invoice, ticket, stock or contract.

## Quick start (Driver)

    git switch -c feature/pipeline
    KIT=path/to/module12-lab-kit/day6-pipeline/<app>/starter
    cp $KIT/data/landing/*.csv data/landing/
    cp $KIT/src/app/pipeline.py src/app/
    cp $KIT/check_pipeline.py .
    printf "data/stage/\nreports/\n" >> .gitignore
    uv run python check_pipeline.py

## Run it for real

    uv run alembic upgrade head && uv run python -m app.load      (a fresh copy of Module 7's data)
    uv run python -m app.pipeline backfill --start 2026-12-14 --end 2026-12-16
    uv run python -m app.pipeline status
