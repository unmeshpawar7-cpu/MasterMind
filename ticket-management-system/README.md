# Ticket Management System

A support ticket triage and management system, built by following Modules 3 to 15 of the
*Zero to Production* programme. It has three parts that share one database:

- **A data layer** that loads, cleans, validates, ingests and reconciles helpdesk tickets (Modules 3–13),
  joined up into one **ticket pipeline** (`app.etl`) that loads CSV, JSON and API feeds into the app with a
  contract, a quality gate, duplicate and rejected-row tracking, retries, resume and a run log.
- **A REST API**: v1 is the course contract, v2 is full ticket management, with accounts, roles,
  comments, activity history and dashboards (Modules 14–15).
- **A browser UI**, served by the API, for requesters, support agents and admins.

| Document | Contents |
| --- | --- |
| [MODULE_IMPLEMENTATION_PLAN.md](MODULE_IMPLEMENTATION_PLAN.md) | What each module contributes, decisions on unclear requirements, verification evidence |
| [PROJECT_ARCHITECTURE.md](PROJECT_ARCHITECTURE.md) | Stack, layers, folder structure, security design |
| [DATABASE_DESIGN.md](DATABASE_DESIGN.md) | Tables, keys, rules, indexes, migrations, seed data |
| [API_DOCUMENTATION.md](API_DOCUMENTATION.md) | Every endpoint, roles, request and response shapes |
| [LOGIC.md](LOGIC.md) | How every feature works, with its files, functions and tables |
| [PIPELINE_DOCUMENTATION.md](PIPELINE_DOCUMENTATION.md) | Running, monitoring and recovering the ticket pipeline |
| [DATA_CONTRACTS.md](DATA_CONTRACTS.md) | The feed rules as enforced: contract, duplicates, business rules, quality gate |
| [PROJECT_GAP_ANALYSIS.md](PROJECT_GAP_ANALYSIS.md) | Course requirements against this project, gaps found and how they were closed |

## Features

- Registration, sign-in and sign-out (sign-out revokes the token on the server), password change, profile.
- Four roles: **Requester** (`user`), **Viewer**, **Support agent** (`clerk`) and **Admin**. Requesters only
  ever see their own tickets.
- Tickets with title, description, customer, category, priority (Low, Medium, High, Critical) and status
  (Open, In progress, Pending, Resolved, Closed). Agents can assign them; admins can delete them.
- Search, filters (status, priority, category, assignee, open only, mine), sorting and paging.
- Comments, plus a field-by-field activity history for every ticket. History survives deletion.
- A dashboard with counts by status and priority, high-priority, assigned and unassigned work, and recent
  activity. An admin dashboard adds users by role, open tickets per agent and tickets per category.
- Ticket analytics: tickets created and resolved per week, open backlog by age, tickets per category, and
  average and median time to resolve.
- Admin tools for users (create, change role, deactivate, reset password), categories and the activity monitor.
- A data pipeline screen for admins: run a feed, follow its stages and log, see data-quality metrics, rejected
  rows with their reasons, rejections by rule across runs, and resume a failed run.

## Technology stack

Python 3.12 · uv · FastAPI + uvicorn · Pydantic · SQLAlchemy Core · Alembic · SQLite (development) or
PostgreSQL (production) · PyJWT + PBKDF2 password hashes · pandas, Polars, Pandera · httpx · pytest.
The UI is plain HTML, CSS and JavaScript modules, with no framework and no build step.

## Prerequisites

- [uv](https://docs.astral.sh/uv/) 0.5 or newer. It installs Python 3.12 itself (pinned in `.python-version`).
- Optional: PostgreSQL 14 or newer, for a production-style database.
- Optional: Git. Some course checkers look at the Git workflow.

## Installation

```bash
cd ticket-management-system
uv sync                       # creates .venv with every dependency from uv.lock
```

## Configuration

Copy the example file and set a signing secret:

```bash
cp .env.example .env
uv run python -c "import secrets; print(secrets.token_hex(32))"    # paste the result after JWT_SECRET=
```

| Variable | Default | Meaning |
| --- | --- | --- |
| `JWT_SECRET` | none (required) | At least 32 characters; signs the login tokens. Without it, logins fail with a clear error |
| `DATABASE_URL` | `sqlite:///db/dev.db` | e.g. `postgresql://app:secret@localhost:5432/tickets` |
| `APP_ENV` | `dev` | `prod` stops accounts in `config/users.json` from signing in before the seed has copied them into the database |
| `TOKEN_MINUTES` | 30 | How long a token lasts |
| `ALLOW_REGISTRATION` | true | Set to false to allow only admin-created accounts |
| `LOGIN_MAX_FAILURES`, `LOGIN_WINDOW_SECONDS` | 5, 900 | Failed logins per username before a 429 |
| `LOG_LEVEL` | INFO | DEBUG, INFO, WARNING, ERROR |
| `API_BASE_URL`, `API_TOKEN` | see file | Module 11 ingestion from the helpdesk API |

`.env` is ignored by Git. Real environment variables win over `.env`.

The training accounts in `config/users.json` can sign in (and are copied into the database) only while the
database holds nothing but training accounts. Once you add your own accounts or rename a training account,
only the database's accounts sign in, so a renamed training account does not come back from its old password.

## Database setup

```bash
uv run alembic upgrade head          # create or update the schema (6 migrations)
uv run python -m app.load            # load the 30 reference tickets (a reset; --force once the app holds its own data)
uv run python -m app.seed            # accounts, categories and demo ticket details (safe to rerun)
```

For PostgreSQL, create an empty database, set `DATABASE_URL` in `.env`, and run the same three commands.

## Running the application

```bash
uv run uvicorn app.api.main:app --reload
```

| Address | What |
| --- | --- |
| <http://127.0.0.1:8000/> | The web UI |
| <http://127.0.0.1:8000/docs> | Interactive API documentation (Authorize with a username and password) |
| <http://127.0.0.1:8000/health> | Health check |

### Development accounts

Created by `python -m app.seed` from `config/users.json`. **These are training passwords for local
development only.** Change them (or remove the accounts from `config/users.json`) before any shared use.

| Username | Password | Role |
| --- | --- | --- |
| `admin` | `admin-pass-1` | Admin |
| `cleo` | `cleo-pass-1` | Support agent |
| `sam` | `sam-pass-1` | Support agent |
| `vera` | `vera-pass-1` | Viewer |
| `uma` | `uma-pass-1` | Requester |

New requester accounts can be registered from the sign-in page. To add a bootstrap account with any role:
`uv run python -m app.api.security add <username> <user|viewer|clerk|admin>` (it asks for the password).

## Running the tests

```bash
uv run pytest                        # 143 tests: course safety net, API, security, migrations, pipeline, UI wiring
```

To run the same suite on PostgreSQL, point it at an **empty, disposable** database; it is wiped for every test:

```bash
TEST_DATABASE_URL=postgresql://postgres@localhost:5432/tickets_test uv run pytest
```

The course's self-checkers, one per lab, run from the repository root:

```bash
uv run python check_api.py           # likewise check_models, check_loaders, check_tests, check_sql,
                                     # check_schema, check_migrations, check_recon, check_clean,
                                     # check_transform, check_contract, check_ingest, check_pipeline,
                                     # check_access
uv run python review_v02.py          # the Module 13 Gate 2 pipeline review
```

On Windows, set `PYTHONUTF8=1` first (`$env:PYTHONUTF8 = "1"` in PowerShell), because some checkers print `₹`.

## The data layer (Modules 4–13)

| Module | Command | Result |
| --- | --- | --- |
| 4–5 | `uv run python -m app.cli data/tickets.csv` | Loads a file, logs rejected rows, prints the daily digest, writes `reports/summary.json` |
| 6 | `uv run python -m app.query sql/q3_by_status.sql` | Runs a SQL question on the SQLite playground |
| 7 | `uv run python -m app.plan` | Shows that the status/date index is used |
| 8 | `uv run python -m app.load_sources` then `uv run python -m app.reconcile` | Loads work logs and writes `reports/exceptions.csv` |
| 9 | `uv run python -m app.clean` then `uv run python -m app.transform` | Cleans the messy export; writes three reports |
| 10 | `uv run python -m app.ingest --as-of 2026-12-15T09:00:00` | Contract, quarantine and quality gate on the daily batch |
| 11 | `uv run python tools/mock_api.py --data data/api/tickets_day5.csv` (second terminal), then `API_TOKEN=lab-token-123 uv run python -m app.pull api` and `uv run python -m app.pull files` | Lands API pages and inbox files once each |
| 12 | `uv run python -m app.pipeline backfill --start 2026-12-14 --end 2026-12-16` | Upserts landed changes into `tickets`; safe to rerun |

The pipeline reads `data/landing/tickets_api.csv`. Landing data is not committed, so on a fresh checkout
copy the course's landing file first: `cp data/fixtures/tickets_api_landing.csv data/landing/tickets_api.csv`.

## The ticket pipeline

```bash
uv run python -m app.etl run data/inbox/tickets_2026-12-13.csv     # also .json files and data/landing extracts
uv run python -m app.etl runs                                       # run history
uv run python -m app.etl show 1                                     # counts, log and rejected rows of run 1
uv run python -m app.etl resume 1                                   # continue a failed run
```

Admins can do the same from **Pipeline** in the UI. See [PIPELINE_DOCUMENTATION.md](PIPELINE_DOCUMENTATION.md).

## Project layout

```text
src/app/            the Python package: data layer, schema, seed
src/app/etl/        the ticket pipeline: stages, run store, runner
src/app/api/        the API: app factory, v1, v2 routers, services, repositories, security
src/app/web/        the browser UI
migrations/         Alembic migrations
tests/              pytest suites
data/, sql/         course data sets and SQL files
config/users.json   bootstrap accounts
```

See [PROJECT_ARCHITECTURE.md](PROJECT_ARCHITECTURE.md) for the full tree.

## Known limitations

- The login limiter and token revocation are per account and server side. The limiter's counts live in
  the server process, so they reset on restart and are not shared between several server processes.
- Signing out ends **every** session of the account: tokens carry only the four course claims (no token ID).
- Changes made through API v1 or the course's Module 12 pipeline (`app.pipeline`) are not written to the
  activity log; changes made by the ticket pipeline (`app.etl`) are.
- Pipeline runs started from the UI run inside the request, with no file-size limit: fine for the course's feeds,
  not for large files (100,000 rows take about 3 s and peak at about 195 MB of memory). Loads of simultaneous runs take turns. See
  [PROJECT_GAP_ANALYSIS.md](PROJECT_GAP_ANALYSIS.md#5-decisions-and-remaining-limits).
- The UI has no automated tests in the pytest suite (that would need a browser dependency); it was checked
  end to end in a browser during development (see the implementation plan, section 6).
- The app uses one light theme; it does not follow the operating system's dark mode.

## Before a production deployment

The application is **not production-ready**. The code is tested, but these are still open:

**Remaining risks**
- Average and median time to resolve read every resolved ticket on each dashboard view (an all-time figure).
- A run killed mid-stage stays `running` until someone resumes it; there is no stale-run detection.
- Resume reuses files in `data/stage/runs/`, so it needs the same disk.
- Running an older feed after a newer one puts the older values back (the run history shows it).
- Rejected rows keep the raw record, including customer names, with no retention limit.
- SQLite: a load waiting more than 5 s for another load fails with `database is locked` and is retried, and long
  loads block the app's own writes.
- `/docs` is open, there is no request size limit, registration is open, and text search scans every ticket.

**Not yet tested**: three or more runs at once, several server processes, feeds over 100,000 rows, network or
database failover, `APP_ENV=prod` behind a proxy, browsers other than Edge, and screen readers.

**Required before deploying**
- PostgreSQL (not SQLite), with `uv run alembic upgrade head`.
- `APP_ENV=prod` and a strong signing secret. Never run the demo seed: it creates accounts with training passwords.
- A reverse proxy for HTTPS, request size limits and per-address rate limiting; one server process, or the login
  limiter moved to shared storage; `/docs` restricted.
- Large feeds run from the command line or a scheduler, not the web page; `data/stage/` on a persistent disk, with
  finished runs cleared regularly.
- Monitoring of `/health` and alerts on pipeline runs that are `failed`, `blocked` or stuck in `running`; database
  backups.
