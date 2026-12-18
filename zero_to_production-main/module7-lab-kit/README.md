# Module 7 lab kit: Data modelling and database changes

Needs the squad repository at the end of Module 6, Python 3.10 or newer and uv.
The default database is a SQLite file (db/dev.db): nothing to install. To use PostgreSQL,
set DATABASE_URL in .env, for example postgresql://app:secret@localhost:5432/appdb.

| Path | Used in | What it is |
| --- | --- | --- |
| demo/constraints_demo.py | Live demo 1 (invoice) | Six inserts: one stored, five refused |
| day3-schema/<app>/starter/src/app/schema.py | Day 3 lab | Two tables; TODOs 2-5 add the keys and rules |
| day3-schema/<app>/starter/src/app/database.py | Day 3 lab | The engine, from DATABASE_URL (SQLite by default) |
| day3-schema/<app>/starter/src/app/load.py | Day 3 lab | Loads data/<table>_db.csv into both tables |
| day3-schema/<app>/starter/check_schema.py | Day 3 lab | Self-checker: seven PASS/TODO lines |
| day4-migrations/<app>/starter/alembic.ini, migrations/ | Day 4 lab | Alembic, set up to read DATABASE_URL and schema.py |
| day4-migrations/<app>/starter/src/app/schema.py | Day 4 lab | Day 3's schema with TODOs 3-4 (notes column, index) |
| day4-migrations/<app>/starter/src/app/plan.py | Day 4 lab | Prints the query plan |
| day4-migrations/<app>/starter/check_migrations.py | Day 4 lab | Self-checker: seven PASS/TODO lines |
| */<app>/solution/ | Facilitator | Finished files, including two example migrations |

<app> is invoice, ticket, stock or contract.

## Day 3 (Driver)

    git switch -c feature/schema
    uv add sqlalchemy
    KIT=path/to/module7-lab-kit/day3-schema/<app>/starter
    cp $KIT/src/app/*.py src/app/
    cp $KIT/check_schema.py .
    uv run python -m app.schema
    uv run python check_schema.py

## Day 4 (Driver)

    git switch -c feature/migrations
    uv add alembic "psycopg[binary]"
    KIT=path/to/module7-lab-kit/day4-migrations/<app>/starter
    cp $KIT/alembic.ini .
    cp -r $KIT/migrations .
    cp $KIT/src/app/schema.py $KIT/src/app/plan.py src/app/
    cp $KIT/check_migrations.py .
    uv run alembic revision --autogenerate -m "create <parties> and <table>"
    uv run alembic upgrade head
    uv run python check_migrations.py
