# Module 15 lab kit: Persistence and access boundaries

Needs the squad repository at the end of Module 14 (src/app/api/, Module 7's schema, migrations and loader), Python 3.10 or newer and uv.
New packages: uv add pyjwt python-multipart

| Path | Used in | What it is |
| --- | --- | --- |
| demo/transaction_demo.py | Live demo 2 (invoice) | A new vendor and a bad invoice: both rolled back |
| demo/injection_demo.py | Live demo 4 (invoice) | SQL glued from text vs sent as a parameter |
| day8-persistence/<app>/starter/src/app/api/repository.py | Lab, Day 8 | SqlRepository: TODOs 1-3 (get, add in one transaction, update) |
| day8-persistence/<app>/starter/src/app/api/security.py | Lab, Day 9 | Passwords, tokens and roles: TODOs 4-5 (with Day 8 placeholders) |
| day8-persistence/<app>/starter/src/app/api/main.py | Lab | Module 14's API plus the changes marked "# Module 15" (database, /token, roles) |
| day8-persistence/<app>/starter/config/users.json | Lab | Two lab users: vera (viewer, vera-pass-1) and cleo (clerk, cleo-pass-1), stored as salted hashes |
| day8-persistence/<app>/starter/check_access.py | Lab | Self-checker: seven PASS/TODO lines (its own scratch database) |
| day8-persistence/<app>/starter/check_api.py | Lab | Module 14's contract checker, updated to act as a logged-in clerk |
| day8-persistence/<app>/solution/ | Facilitator | Finished files |

<app> is invoice, ticket, stock or contract. The lab passwords are for training only: never reuse them.

## Quick start (Driver)

    git switch -c feature/persistence
    uv add pyjwt python-multipart
    KIT=path/to/module15-lab-kit/day8-persistence/<app>/starter
    cp $KIT/src/app/api/*.py src/app/api/
    mkdir -p config && cp $KIT/config/users.json config/
    cp $KIT/check_access.py $KIT/check_api.py .
    echo "JWT_SECRET=$(python3 -c 'import secrets; print(secrets.token_hex(32))')" >> .env
    echo "JWT_SECRET=change-me-to-64-hex-characters" >> .env.example
    uv run alembic upgrade head && uv run python -m app.load
    uv run python check_access.py

## Run it

    uv run uvicorn app.api.main:app --reload       then http://127.0.0.1:8000/docs and "Authorize"
