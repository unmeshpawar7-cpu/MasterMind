# Module 6 lab kit: SQL retrieval and aggregation

Needs the squad repository at the end of Module 5, Python 3.10 or newer and uv.
SQLite is built into Python, so there is nothing else to install. Every query also runs
unchanged on PostgreSQL, which the app moves to in Module 7.

| Path | Used in | What it is |
| --- | --- | --- |
| day3-sql/<app>/starter/data/<table>_db.csv | Demos and lab | 30 valid rows for the database |
| day3-sql/<app>/starter/src/app/db.py | Demos and lab | Builds db/app.db from the data file; runs SQL |
| day3-sql/<app>/starter/src/app/query.py | Demos and lab | uv run python -m app.query "<SQL>" or a .sql file |
| day3-sql/<app>/starter/sql/q1-q6 | Lab | Six questions, each with a TODO |
| day3-sql/<app>/starter/check_sql.py | Lab | Self-checker: seven PASS/TODO lines |
| day3-sql/<app>/solution/ | Facilitator | The six answers, plus a stretch query q7_running_total.sql |

<app> is invoice, ticket, stock or contract: the app your cohort voted for.

## Quick start (Driver, in the squad repository)

    git switch main
    git fetch origin && git merge origin/main
    git switch -c feature/sql
    KIT=path/to/module6-lab-kit/day3-sql/<app>/starter
    cp $KIT/data/*_db.csv data/
    cp $KIT/src/app/db.py $KIT/src/app/query.py src/app/
    cp -r $KIT/sql .
    cp $KIT/check_sql.py .
    echo "db/" >> .gitignore
    uv run python -m app.query "SELECT COUNT(*) FROM <table>"
    uv run python check_sql.py
