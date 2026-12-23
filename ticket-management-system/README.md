# Ticket Management System

[![CI](https://github.com/unmeshpawar7-cpu/MasterMind/actions/workflows/ci.yml/badge.svg?branch=TEST1)](https://github.com/unmeshpawar7-cpu/MasterMind/actions/workflows/ci.yml)

A support ticket triage and management system, built by following Modules 3 to 21 of the
*Zero to Production* programme. It has these parts, sharing one database:

- **A data layer** that loads, cleans, validates, ingests and reconciles helpdesk tickets (Modules 3–13),
  joined up into one **ticket pipeline** (`app.etl`) that loads CSV, JSON and API feeds into the app with a
  contract, a quality gate, duplicate and rejected-row tracking, retries, resume and a run log.
- **A REST API**: v1 is the course contract, v2 is full ticket management, with accounts, roles,
  comments, activity history and dashboards (Modules 14–15).
- **A browser UI**, served by the API, for requesters, support agents and admins.
- **A Streamlit UI** (`ui/streamlit_app.py`), a second client of the v1 API, and CORS for browser apps (Module 16).
- **A model** that scores a ticket's risk of missing its response deadline: data reasoning, training with MLflow
  tracking, honest evaluation, batch scoring and `POST /api/v1/tickets/score` (Modules 17–19).
- **An assistant** that answers from the support handbook and the live tickets: hybrid retrieval, a validated
  JSON answer, read-only tools, an agent loop, MCP, guardrails, a cost-metered gateway and traces, at
  `POST /api/v1/assistant/ask` and on the web UI's **Assistant** page (Modules 20–21).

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

- A public support portal at `/` (TICKET, in royal blue and navy), built as plain HTML and CSS on the server with no
  JavaScript: a help search, Create New Ticket, four services that preset the ticket form's category, Quick
  Access and an "Online Support" status that shows whether the database answered. `/help` is the Help & Support
  page: searchable FAQs, how to contact the team and the live resolution targets. Its links open the web app.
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
Modules 16–21 add Streamlit, scikit-learn, MLflow (runs kept in a local `mlflow.db`), the Anthropic and OpenAI
clients (used only when you pick a real model) and the MCP SDK.
Modules 26–30 add Docker and Docker Compose (image, staging and release stacks), prometheus-client and the
OpenTelemetry SDK.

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
| `APP_ENV` | `dev` | `prod` stops accounts in `config/users.json` from signing in before the seed has copied them into the database, turns off `/docs`, `/redoc`, `/openapi.json` and registration by default, and sends HSTS |
| `TOKEN_MINUTES` | 30 | How long a token lasts |
| `ALLOW_REGISTRATION` | true (false when `APP_ENV=prod`) | Set to false to allow only admin-created accounts |
| `API_DOCS` | true (false when `APP_ENV=prod`) | Serve the Swagger and ReDoc pages and the OpenAPI document |
| `PUBLIC_STATS` | true (false when `APP_ENV=prod`) | Include live ticket totals in the public overview (`GET /api/v2/public/overview`) for visitors who are not signed in |
| `MAX_BODY_BYTES` | 1048576 | Larger request bodies are refused with `413 payload_too_large` |
| `PIPELINE_STALE_MINUTES` | 60 | A run still `running` after this long is flagged on the Pipeline page as probably stopped |
| `LOGIN_MAX_FAILURES`, `LOGIN_WINDOW_SECONDS` | 5, 900 | Failed logins per username before a 429 |
| `LOG_LEVEL` | INFO | DEBUG, INFO, WARNING, ERROR |
| `API_BASE_URL`, `API_TOKEN` | see file | Module 11 ingestion from the helpdesk API |

`.env` is ignored by Git. Real environment variables win over `.env`.

The training accounts in `config/users.json` can sign in (and are copied into the database) only while the
database holds nothing but training accounts. Once you add your own accounts or rename a training account,
only the database's accounts sign in, so a renamed training account does not come back from its old password.

## Database setup

```bash
uv run alembic upgrade head          # create or update the schema (10 migrations; the last adds customers.priority)
uv run python -m app.load            # load the 30 reference tickets (a reset; --force once the app holds its own data)
uv run python -m app.seed            # accounts, categories and demo ticket details (safe to rerun)
uv run python -m app.seed --fix-dates # only move future opened dates to the day each ticket was recorded
uv run python -m app.seed --history  # optional demo data: tops up to ~200 tickets over the last 90 days (adds, never deletes)
```

A database upgraded on TEST1 before main was merged in (its version is `m29a0priority`, but it has no
`assistant_actions` table) needs one fix-up, which only adds that table:
`uv run alembic stamp 2f1116692cbf && uv run alembic upgrade b428731d9aa1 && uv run alembic stamp head`.

For PostgreSQL, create an empty database, set `DATABASE_URL` in `.env`, and run the same three commands.

## Running the application

```bash
uv run uvicorn app.api.main:app --reload
```

| Address | What |
| --- | --- |
| <http://127.0.0.1:8000/> | The support portal (no JavaScript); <http://127.0.0.1:8000/help> is Help & Support |
| <http://127.0.0.1:8000/app/> | The web app: sign in, dashboard, tickets, admin |
| <http://127.0.0.1:8000/docs> | Interactive API documentation (Authorize with a username and password) |
| <http://127.0.0.1:8000/health> | Liveness check (the process answers) |
| <http://127.0.0.1:8000/health/ready> | Readiness check (the database answers); 503 when it does not |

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
uv run pytest                        # 259 tests: course safety net, API, security, pipeline, UI wiring, model, assistant
```

To run the same suite on PostgreSQL, point it at an **empty, disposable** database; it is wiped for every test:

```bash
TEST_DATABASE_URL=postgresql://postgres@localhost:5432/tickets_test uv run pytest
```

Browser tests drive the web UI in a real browser against a live server on a scratch database: every screen,
the dashboard figures and filters against the API, role limits, raising a ticket, phone width, and an axe-core
accessibility scan of all 12 screens (no findings at any level is the pass mark). They live in `e2e/`, outside
`tests/`, so the course's `check_tests` stays browser-free:

```bash
uv run --group e2e playwright install chromium firefox    # once
uv run --group e2e pytest e2e                             # 63 tests; E2E_BROWSER=firefox for Firefox
```

GitHub Actions runs all of this on every push to TEST1 or main ([.github/workflows/ci.yml](../.github/workflows/ci.yml)):
lint, the suite on SQLite and on PostgreSQL 18, the browser tests in Chromium and Firefox, every course checker
on a freshly built database (the Module 26-29 checkers build the image and start the stacks there, with Docker),
and the Module 21 checkpoint.

The course's self-checkers, one per lab, run from the repository root. `check_pipeline` (Module 12) reads the
kit's landing file: copy it in first with `mkdir -p data/landing && cp data/kit/tickets_api.csv data/landing/`.

```bash
uv run python check_api.py           # likewise check_models, check_loaders, check_tests, check_sql,
                                     # check_schema, check_migrations, check_recon, check_clean,
                                     # check_transform, check_contract, check_ingest, check_pipeline,
                                     # check_access, check_ui, check_reasoning, check_model, check_llm
uv run python review_v02.py          # the Module 13 Gate 2 pipeline review
uv run python check_assistant.py     # Module 21 (the course kit's checker; signs in as vera: see the note below)
uv run python checkpoint.py          # Module 21's eight scenarios against the live API
uv run python check_spec.py          # Modules 22-25: check_spec, check_summary, check_change, check_capstone
uv run python check_container.py     # Modules 26-29: check_container, check_cloud, check_obs, check_release (Docker)
uv run python check_incident.py --who YOURNAME   # Module 30: your own timed incident and postmortem
```

`check_eval.py` (Module 19), `check_assistant.py` and `checkpoint.py` (Module 21) sign in with the course's training account `vera`. This app only accepts training
accounts while the database holds nothing else, so run it on a scratch database:
`DATABASE_URL=sqlite:///db/check_eval.db uv run alembic upgrade head`, then
`DATABASE_URL=sqlite:///db/check_eval.db uv run python check_eval.py` (likewise for the other two).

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

## Modules 16–21: UI client, model and assistant

```bash
uv run streamlit run ui/streamlit_app.py --server.headless true   # Streamlit UI on :8501 (API running on :8000)
uv run python -m app.reasoning                    # Module 17: label rate, time split, baselines, recall by group
uv run python -m app.ml.train                     # Module 18: four candidates, MLflow runs, models/champion.joblib
uv run python -m app.ml.evaluate                  # Module 19: time folds, holdout, calibration -> models/final.joblib
uv run python -m app.ml.serve data/history/tickets_history.csv scores.csv   # batch scoring
uv run python -m app.llm.ask "How quickly must an urgent ticket get a first response?"   # Module 20
uv run python -m app.llm.evals                    # Module 20: golden-set evals and blueprint comparison
uv run python -m app.llm.mcp_client               # Module 21: our read-only tools over MCP
```

- `POST /api/v1/tickets/score` answers 503 until `app.ml.train` and `app.ml.evaluate` have made `models/final.joblib`.
- The assistant uses `LLM_PROVIDER` from `.env`. The default, `offline`, is a stand-in that is **not a language
  model**: it picks a tool by keywords and copies sentences from the handbook, so everything runs with no key.
  Set `anthropic` or `openai` (with a key in `.env`) for a real model; see `.env.example` for prices and the budget.
- The model was trained on the course's 600 example tickets in `data/history/`, not on this desk's tickets: the
  app's tickets have no attachments, channel or SLA-breach label to learn from.
- The problem card is [docs/problem-card.md](docs/problem-card.md); the Module 16 reading worksheet and the
  Module 17 activities are in `docs/`.

## Modules 22–30: specs, agents, containers and operations

```bash
uv run python tools/spec_lint.py docs/api-spec-v1.md   # Module 22: are the acceptance criteria testable?
uv run python tools/pack_task.py docs/tasks/T2-create.md > task-prompt.md   # one task as a prompt for an agent
uv run python -m app.aging.cli --today 2027-03-20      # Module 24: the aging report (characterization tests pin it)
uv run python -m app.notices.cli --today 2027-03-20 --dry-run   # Module 25: the notices batch (capstone, CR-31)
docker build -t squad-app-api:dev . && docker compose up -d --wait   # Module 26: the app and PostgreSQL
uv run python -m app.settings                          # Module 27: the settings for APP_ENV, secrets masked
curl -s localhost:8000/metrics | grep http_requests_total   # Module 28: RED metrics by route
uv run python tools/drift_report.py                    # Module 28: six weeks of drift (PSI)
uv run python tools/release.py release --image squad-app-api:v1.1   # Module 29: blue-green with a canary
uv run python tools/ct_pipeline.py                     # Module 29: champion and challenger
uv run python tools/incident.py start --who YOURNAME   # Module 30: the solo incident (the clock runs)
```

- **Specs first (22-23):** `docs/api-spec-v1.md` and `docs/specs/summary.md` are the contracts; `tests/acceptance/`
  holds one test per criterion; `docs/tasks/` holds agent-sized tasks; [AGENTS.md](AGENTS.md) tells coding agents how
  this repository works. `GET /api/v1/tickets/summary` was built from its spec.
- **Unfamiliar code (24-25):** the aging and notices packages come with discovery maps, impact notes, golden files
  and change records in `docs/discovery/` and `docs/capstone/`. The capstone files are the kit's worked example
  (CR-31): the capstone is individual, so each person writes their own brief, spec, notes and pull request record.
- **Containers and cloud (26-27):** a two-stage, non-root image; Compose for db, migrate and api; a staging override
  with secrets as files, a least-privilege database login and a private database network. `app/settings.py` refuses
  unsafe staging and production settings.
- **Observability (28):** every request logs one JSON line with its request ID and trace ID; `/metrics` serves
  request counts and durations by route; two alerts with a runbook; a drift report and a monitoring plan.
- **Releases (29):** a router for blue-green and canary releases with smoke tests, an expand-only migration
  (`customers.priority`), a timed backup and restore drill, and a model registry with champion and challenger.
- **Incidents (30):** the runbook, incident and postmortem templates, and the tools for the timed solo incident.
  `check_incident.py` scores each person's own incident, so it is not run in CI.
- Docker is needed for the live parts of Modules 26-30. Without it, those checkers report what they can and mark
  the rest TODO; GitHub Actions runs them in full.

## Project layout

```text
src/app/            the Python package: data layer, schema, seed
src/app/etl/        the ticket pipeline: stages, run store, runner
src/app/api/        the API: app factory, v1, v2 routers, services, repositories, security
src/app/web/        the browser UI
src/app/ui/, ui/    the Streamlit UI's API client and screens (Module 16)
src/app/ml/         features, training, tracking, evaluation and serving (Modules 18-19)
src/app/llm/        retrieval, RAG, evals, tools, agent, guardrails, gateway, tracing, MCP (Modules 20-21)
src/app/aging/, src/app/notices/   the unfamiliar-code packages (Modules 24-25)
src/app/settings.py, observability.py, router.py ...   environments, logs and metrics, releases (Modules 27-29)
prompts/            the assistant's prompt versions (Module 21)
data/history/, data/handbook/   the model's training history and the assistant's handbook
migrations/         Alembic migrations
tests/              pytest suites; tests/acceptance/ holds one test per spec criterion (Modules 22-25)
e2e/                browser tests
docs/               specs, tasks, reviews, discovery notes, capstone, cloud, observability, release and incident records
tools/              course tools: spec_lint, pack_task, map_code, release, backup, incident, drift reports ...
Dockerfile, compose*.yaml, deploy/   the image, the dev, staging and release stacks, IAM policy and alerts (Modules 26-29)
monitoring/, incidents/, models/registry.json   drift data, an incident log, the model registry (Modules 28-29)
data/, sql/         course data sets and SQL files
config/users.json   bootstrap accounts
AGENTS.md           how coding agents work in this repository (Module 22)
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
- The app uses one light theme; it does not follow the operating system's dark mode.
- The assistant's cache, daily spend and p95 latency live in the server process: they reset on restart and are
  not shared between several server processes. Guardrails are pattern checks: they stop common attacks, not all.

## Before a production deployment

The application is **not production-ready**. The code is tested, but these are still open:

**Remaining risks**
- Average and median time to resolve read every resolved ticket on each dashboard view (an all-time figure).
- A run killed mid-stage stays `running` until someone resumes it. The Pipeline page flags it after
  `PIPELINE_STALE_MINUTES`, but nothing resumes it automatically.
- Resume reuses files in `data/stage/runs/`, so it needs the same disk.
- Running an older feed after a newer one puts the older values back (the run history shows it).
- Rejected rows keep the raw record, including customer names, with no retention limit.
- SQLite: a load waiting more than 5 s for another load fails with `database is locked` and is retried, and long
  loads block the app's own writes.
- Text search scans every ticket (no full-text index).
- All team accounts in the local demo database share one password; give each person their own before real use.
- The SLA model has never seen this desk's tickets; its scores are a demonstration until it is retrained on real,
  labelled history. Assistant traces have no retention limit. The offline stand-in is not a language model.

**Not yet tested**: the assistant with a real model provider (only the offline stand-in was run), several server processes, feeds over 100,000 rows, network or
database failover, `APP_ENV=prod` behind a proxy, Safari, and screen readers (the axe scan checks the markup, not
a screen reader's experience).

**Required before deploying**
- PostgreSQL (not SQLite), with `uv run alembic upgrade head`.
- `APP_ENV=prod` and a strong signing secret. Never run the demo seed: it creates accounts with training passwords.
- A reverse proxy for HTTPS and per-address rate limiting; one server process, or the login limiter moved to
  shared storage. (`APP_ENV=prod` already hides `/docs`, closes registration, sends HSTS and the app refuses
  bodies over `MAX_BODY_BYTES`.)
- Large feeds run from the command line or a scheduler, not the web page; `data/stage/` on a persistent disk, with
  finished runs cleared regularly.
- Monitoring of `/health` (liveness) and `/health/ready` (database) and alerts on pipeline runs that are `failed`,
  `blocked` or flagged as stuck (`stale_runs` in `GET /api/v2/pipeline/summary`); database
  backups.

## MasterMind AI

Open the floating ticket mascot on any signed-in browser page. See the
[local Ollama setup and chat guide](docs/mastermind-ai.md) for model settings,
supported actions, permission checks, troubleshooting and verification.
