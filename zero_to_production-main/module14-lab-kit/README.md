# Module 14 lab kit: HTTP and API implementation (Python)

Needs the squad repository at the end of Module 13 (data/<plural>_db.csv from Module 6), Python 3.10 or newer and uv.
New packages: uv add fastapi uvicorn

| Path | Used in | What it is |
| --- | --- | --- |
| demo/hello_api.py | Live demo 1 | The smallest useful FastAPI app |
| demo/async_demo.py | Live demo 5 (Day 8) | Three slow calls, one after another vs together |
| day7-api/<app>/starter/docs/api-spec-v1.md | Lab | The v1 spec with 10 acceptance criteria (the Module 22 spec, written out) |
| day7-api/<app>/starter/src/app/api/store.py | Lab | The in-memory store (Module 15 replaces it with the database) |
| day7-api/<app>/starter/src/app/api/main.py | Lab | Models and endpoints: TODOs 1-4 on Day 7, TODOs 5-6 on Day 8 |
| day7-api/<app>/starter/check_api.py | Lab | Self-checker: seven PASS/TODO lines, through FastAPI's TestClient |
| day7-api/<app>/solution/ | Facilitator | Finished files |

<app> is invoice, ticket, stock or contract.

## Quick start (Driver)

    git switch -c feature/api-v1
    uv add fastapi uvicorn
    KIT=path/to/module14-lab-kit/day7-api/<app>/starter
    mkdir -p src/app/api docs
    cp $KIT/src/app/api/*.py src/app/api/
    cp $KIT/docs/api-spec-v1.md docs/
    cp $KIT/check_api.py .
    uv run python check_api.py

## Run it

    uv run uvicorn app.api.main:app --reload       then open http://127.0.0.1:8000/docs
