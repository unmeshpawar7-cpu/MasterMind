# Module 9 lab kit: Python data transformation

Needs the squad repository at the end of Module 8, Python 3.10 or newer and uv.
New packages: uv add pandas polars

| Path | Used in | What it is |
| --- | --- | --- |
| demo/messy_demo.csv, demo/day4_demo.py | Live demo 1 (Day 4, invoice) | Six messy rows, cleaned step by step |
| demo/day5_demo.py | Live demos 2-3 (Day 5, invoice) | Group, pivot, melt, merge, SQL vs pandas, speed, Polars |
| day4-clean/<app>/starter/data/raw/<plural>_export.csv | Day 4 lab | The raw export: 47 rows, messy on purpose |
| day4-clean/<app>/starter/src/app/clean.py | Day 4 lab | The cleaning pipeline with TODOs 1-5 |
| day4-clean/<app>/starter/check_clean.py | Day 4 lab | Self-checker: seven PASS/TODO lines |
| day5-transform/<app>/starter/src/app/transform.py | Day 5 lab | Reports with TODOs 1-3, 5, 6 |
| day5-transform/<app>/starter/sql/transform/party_totals.sql | Day 5 lab | TODO 4: the same question in SQL |
| day5-transform/<app>/starter/check_transform.py | Day 5 lab | Self-checker: seven PASS/TODO lines |
| */<app>/solution/ | Facilitator | Finished files |

<app> is invoice, ticket, stock or contract.

## Day 4 (Driver)

    git switch -c feature/clean
    uv add pandas polars
    KIT=path/to/module9-lab-kit/day4-clean/<app>/starter
    cp -r $KIT/data/raw data/
    cp $KIT/src/app/clean.py src/app/
    cp $KIT/check_clean.py .
    uv run python check_clean.py

## Day 5 (Driver)

    git switch -c feature/transform
    KIT=path/to/module9-lab-kit/day5-transform/<app>/starter
    cp $KIT/src/app/transform.py src/app/
    mkdir -p sql && cp -r $KIT/sql/transform sql/
    cp $KIT/check_transform.py .
    uv run python -m app.clean
    uv run python check_transform.py
