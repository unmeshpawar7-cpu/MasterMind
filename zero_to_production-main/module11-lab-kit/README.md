# Module 11 lab kit: Ingestion from files and APIs

Needs the squad repository at the end of Module 10, Python 3.10 or newer and uv.
New package: uv add httpx

| Path | Used in | What it is |
| --- | --- | --- |
| day5-ingest/<app>/starter/data/inbox/ | Lab, Live demo 1 | Three daily CSV files and one resent copy under a new name |
| day5-ingest/<app>/starter/data/api/<plural>_day5.csv | Lab, Live demos 2-3 | What the mock API serves on Day 5 (25 records) |
| day5-ingest/<app>/starter/data/api/<plural>_day6.csv | Lab, Live demo 4 | Day 6: 4 changed and 2 new records |
| day5-ingest/<app>/starter/tools/mock_api.py | Lab, demos | A small REST API (standard library only): token, pages, a 503 and a 429 |
| day5-ingest/<app>/starter/src/app/sources.py | Lab | Files (TODOs 1-2), API client (TODOs 3-4), incremental load (TODO 5, Day 6) |
| day5-ingest/<app>/starter/src/app/pull.py | Lab | The command line: python -m app.pull files / api |
| day5-ingest/<app>/starter/check_ingest.py | Lab | Self-checker: seven PASS/TODO lines (starts its own mock API) |
| day5-ingest/<app>/starter/.env.example | Lab | The settings a real deployment would need (never commit .env) |
| day5-ingest/<app>/solution/ | Facilitator | Finished files |

<app> is invoice, ticket, stock or contract.

## Quick start (Driver)

    git switch -c feature/ingest
    uv add httpx
    KIT=path/to/module11-lab-kit/day5-ingest/<app>/starter
    cp -r $KIT/data/inbox $KIT/data/api data/
    mkdir -p tools && cp $KIT/tools/mock_api.py tools/
    cp $KIT/src/app/sources.py $KIT/src/app/pull.py src/app/
    cp $KIT/check_ingest.py $KIT/.env.example .
    printf "data/landing/\nstate/\n" >> .gitignore
    uv run python check_ingest.py

## Run it for real

    Terminal 2:  uv run python tools/mock_api.py --data data/api/<plural>_day5.csv
    Terminal 1:  export API_TOKEN=lab-token-123          (PowerShell: $env:API_TOKEN="lab-token-123")
                 uv run python -m app.pull files
                 uv run python -m app.pull api
