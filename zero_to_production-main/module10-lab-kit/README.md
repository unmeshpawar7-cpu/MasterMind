# Module 10 lab kit: Data contracts and quality checks

Needs the squad repository at the end of Module 9 (src/app/clean.py), Python 3.10 or newer and uv.
New packages: uv add pydantic pandera

| Path | Used in | What it is |
| --- | --- | --- |
| demo/pydantic_demo.py | Live demo 1 (invoice) | One good row, one row with five broken rules |
| demo/pandera_demo.py | Live demo 2 (invoice) | Table rules: duplicates, negatives, unknown statuses |
| demo/bad_batch.csv (and <app>_bad_batch.csv) | Live demo 3 | A batch the quality gate stops |
| day5-contract/<app>/starter/contracts/<plural>.md | Lab | The human contract (fill in the owners) |
| day5-contract/<app>/starter/data/raw/<plural>_batch_2026-12-15.csv | Lab | Today's batch: 40 rows, 10 break the contract |
| day5-contract/<app>/starter/src/app/contract.py | Lab | Row model (TODOs 1-2) and table model (TODO 3) |
| day5-contract/<app>/starter/src/app/dq.py | Lab | Metrics (TODO 4) and the quality gate (TODO 5) |
| day5-contract/<app>/starter/src/app/ingest.py | Lab | The pipeline: clean -> contract -> quarantine -> gate |
| day5-contract/<app>/starter/check_contract.py | Lab | Self-checker: seven PASS/TODO lines |
| day5-contract/<app>/solution/ | Facilitator | Finished files |

<app> is invoice, ticket, stock or contract.

## Quick start (Driver)

    git switch -c feature/contract
    uv add pydantic pandera
    KIT=path/to/module10-lab-kit/day5-contract/<app>/starter
    cp -r $KIT/data/raw/. data/raw/
    cp $KIT/src/app/contract.py $KIT/src/app/dq.py $KIT/src/app/ingest.py src/app/
    mkdir -p contracts && cp $KIT/contracts/*.md contracts/
    cp $KIT/check_contract.py .
    uv run python check_contract.py
    uv run python -m app.ingest --as-of 2026-12-15T09:00:00
