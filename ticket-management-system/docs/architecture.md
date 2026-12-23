# Project architecture

## 1. Technology stack

Every technology below is the one the course teaches; nothing was added except where noted.

| Layer | Choice | Module |
| --- | --- | --- |
| Language | Python 3.12 | Proposal (Python baseline) |
| Project and dependencies | uv, `pyproject.toml`, `uv.lock`, `src/` layout, hatchling | 4 |
| Tests | pytest (fixtures, parametrize, `tmp_path`, `caplog`, FastAPI `TestClient`) | 5, 14 |
| Continuous integration | GitHub Actions (`.github/workflows/ci.yml` at the repository root): lint, tests on SQLite and PostgreSQL 18, course checkers | added |
| Database | SQLite for development (`db/dev.db`), PostgreSQL for production (psycopg 3) | 6, 7 |
| Data access | SQLAlchemy Core (no ORM), Alembic migrations | 7 |
| Data processing | pandas, Polars | 9 |
| Validation | Pydantic (rows and API bodies), Pandera (tables) | 10, 14 |
| HTTP client | httpx | 11 |
| API | FastAPI + uvicorn, OpenAPI | 14 |
| Security | PBKDF2-SHA256 password hashes, PyJWT (HS256), OAuth2 password flow (`python-multipart`) | 15 |
| Front end | HTML, CSS and JavaScript (ES modules) served by the API, no framework, no build step | **Additional**: no module in 4–15 covers a UI |
| Second UI, CORS | Streamlit (`ui/streamlit_app.py`), FastAPI `CORSMiddleware` | 16 |
| Machine learning | scikit-learn Pipelines, joblib, MLflow tracking (local `mlflow.db`) | 18, 19 |
| LLM | `anthropic` and `openai` clients (only with a real provider), an offline stand-in, MCP SDK | 20, 21 |

The front end deliberately avoids a framework and a Node.js build chain: the course has no UI module in
this range, and plain modules keep the whole system runnable with `uv` alone.

## 2. Layers

```text
Browser (src/app/web)  ──HTTP + bearer token──►  FastAPI app (src/app/api/main.py)
                                                   │   middleware: request ID, logging, security headers
             ┌─────────────────────────────────────┼─────────────────────────────────┐
             ▼                                     ▼                                 ▼
   v1 router (course contract)          v2 routers (ticket management)       /token, /health, /docs, /app
   app/api/v1.py                        app/api/v2/routers/*
             │                                     │  dependencies (app/api/deps.py): services, signed-in user
             ▼                                     ▼
   SqlRepository (Module 15)            services (app/api/services/*): rules, permissions,
   app/api/repository.py                one transaction per change
             │                                     │
             │                                     ▼
             │                          repositories (app/api/repositories/*): all SQL, SQLAlchemy Core
             └──────────────────┬──────────────────┘
                                ▼
                 schema.py (tables)  +  Alembic migrations  ──►  SQLite / PostgreSQL
                                ▲
     Data layer (Modules 4–12): loaders → clean → contract/quality gate → ingestion → pipeline (upsert)
```

Services and repositories do not belong to an API version: v1 and v2 are two HTTP contracts over the
same rules and data, which is how Module 14's versioning rule ("v2 side by side, v1 never changes")
stays cheap.

Rules that keep the layers clean:

- **Routers** only translate HTTP to calls: they parse and validate the request with Pydantic,
  call one service method, and shape the response. No SQL and no business rules.
- **Services** hold the rules: who may do what, which fields may change, what gets logged. A service
  method opens **one transaction** (`engine.begin()`), so a change and its activity entries are saved
  together or not at all (Module 12, Module 15).
- **Repositories** are the only place with SQL. Every query is built with SQLAlchemy Core, so every value
  is a bound parameter (OWASP A05, injection).
- **`schema.py`** is the single description of the database. Alembic migrations move real databases
  to it, and `alembic check` proves they agree (Module 7).
- **Errors** leave the API in one shape, `{"error": {"code", "message", "details"}}` (Module 14), raised
  as `AppError` in services and translated in `app/api/errors.py`.
- **Configuration** comes from environment variables and an optional `.env` file (Module 2's
  `config.py`); no secret is in the code.

## 3. Folder structure

```text
ticket-management-system/
├── pyproject.toml, uv.lock, .python-version    Project definition and locked dependencies (Module 4)
├── .env.example                                 Every setting, with safe example values (copy to .env)
├── .gitignore                                   Keeps .env, databases, reports, state and landing data out of Git
├── alembic.ini                                  Alembic settings (Module 7)
├── README.md                                    How to install, configure, run and test
├── AGENTS.md                                    How contributors and coding agents work in this repository
├── Dockerfile, compose*.yaml, .dockerignore     The image; the dev, staging and release stacks (Modules 26-29)
│
├── docs/
│   ├── architecture.md                          This file
│   ├── logic.md                                 How each feature works, with its files, functions and tables
│   ├── api.md                                   Every endpoint, with roles and examples
│   ├── database.md                              Tables, keys, rules, indexes, migrations
│   ├── pipeline.md, data-contracts.md           Running the ticket pipeline; the feed rules it enforces
│   ├── mastermind-ai.md                         The MasterMind AI chat and its local Ollama setup
│   ├── api-spec-v1.md, specs/, tasks/           The v1 contract, feature specs and agent-sized tasks (Modules 14, 22-24)
│   ├── discovery/, reviews/, capstone/          Notes on unfamiliar code, reviews, the capstone (Modules 23-25)
│   ├── cloud/, container/, observability/, release/, incidents/   Operations records and the runbook (Modules 26-30)
│   └── course/                                  Module-by-module plan, gap analysis and the Module 16-17 worksheets
│
├── config/users.json                            Bootstrap accounts with hashed training passwords (Module 15)
├── contracts/tickets.md                         Data contract with the helpdesk export (Module 10)
│
├── data/                                        Course data sets
│   ├── tickets.csv, tickets.json                Module 4 sample files
│   ├── tickets_db.csv                           The 30 reference tickets (Module 6; loaded by app.load)
│   ├── worklogs.csv                             Second source for reconciliation (Module 8)
│   ├── tickets_clean.csv                        Output of app.clean, kept as the course asks (Module 9)
│   ├── raw/                                     Messy export and the daily batch (Modules 9, 10)
│   ├── inbox/, api/                             Files and API data to ingest (Module 11)
│   ├── kit/tickets_api.csv                      The course's landing file; copy it to landing/ (Module 12)
│   └── landing/                                 Working folder for landed data (not committed)
│
├── sql/                                         q1–q7 (Module 6), recon/ (Module 8), transform/ (Module 9)
├── migrations/                                  Alembic environment and the versioned migrations
│
├── src/app/                                     The Python package
│   ├── config.py                                Settings from the environment and .env (Module 2, extended)
│   ├── models.py, sample_data.py                The Ticket record and its parsing rules (Module 3)
│   ├── loaders.py, cli.py, digest.py            File loading, CLI, daily digest, logging (Modules 4, 5)
│   ├── db.py, query.py                          SQLite playground and SQL runner (Module 6)
│   ├── database.py                              Engine from DATABASE_URL; SQLite foreign keys on (Module 7)
│   ├── schema.py                                Every table, key, rule and index (Modules 7, 8, ticket management)
│   ├── load.py, plan.py                         Load the reference data; show a query plan (Module 7)
│   ├── load_sources.py, reconcile.py, sql.py    Reconciliation against work logs (Module 8)
│   ├── clean.py, transform.py                   pandas cleaning and transformation (Module 9)
│   ├── contract.py, dq.py, ingest.py            Data contract, quality metrics and gate (Module 10)
│   ├── sources.py, pull.py                      File and API ingestion (Module 11)
│   ├── pipeline.py                              Rerunnable pipeline with upserts and checkpoints (Module 12)
│   ├── seed.py                                  Development seed: accounts, categories, demo content
│   ├── etl/                                     The ticket pipeline (python -m app.etl), built on Modules 8-12
│   │   ├── stages.py                            Read, clean, duplicates, contract, business rules, quality gate (pandas only)
│   │   ├── store.py                             SQL: run records, rejected rows, upsert with history, reconciliation
│   │   └── runner.py                            Stage order, checkpoints, retries, resume, the command line
│   ├── api/
│   │   ├── main.py                              App factory: wiring only (state, routers, middleware, errors, UI)
│   │   ├── portal.py                            The public support portal at / and /help: server HTML, no JavaScript
│   │   ├── errors.py                            AppError, the one error shape, exception handlers
│   │   ├── middleware.py                        Request ID, request logging, security headers, CSP, HSTS in prod, body-size limit (413)
│   │   ├── security.py                          Passwords, tokens, current user, role ladder (Module 15)
│   │   ├── permissions.py                       Who may see, edit and comment on a ticket
│   │   ├── deps.py                              FastAPI dependencies: services and the signed-in user
│   │   ├── store.py                             In-memory store for the v1 contract checker (Module 14)
│   │   ├── repository.py                        v1 repository on the database (Module 15)
│   │   ├── v1.py                                v1 endpoints, models and /token (Modules 14, 15)
│   │   ├── services/                            auth, users, tickets, categories, dashboard (and analytics), activity,
│   │   │                                        login_limiter, pipeline (monitoring and starting runs)
│   │   ├── repositories/                        users, tickets, comments, categories, customers, activity, common
│   │   └── v2/
│   │       ├── __init__.py                      The /api/v2 router
│   │       ├── schemas.py                       Request and response models (Pydantic)
│   │       ├── pipeline_schemas.py              Models for pipeline monitoring and ticket analytics
│   │       └── routers/                         auth, users, tickets, categories, dashboard, pipeline
│   └── web/                                     The browser UI (additional functionality)
│       ├── index.html, favicon.svg              Single page shell
│       ├── css/                                 theme (shared colours), styles (web app), portal (support portal), mastermind (chat)
│       └── js/
│           ├── app.js, router.js                Start-up, navigation, hash routes with role guards
│           ├── api.js, lookups.js               API client and session; cached categories and agents
│           ├── ui.js, permissions.js            DOM helpers (text only), formatting, bar and line charts; UI-side permissions
│           ├── mastermind.js, assistant-tools.js   The MasterMind AI chat and its Ask assistant and SLA risk tools
│           ├── theme.js                         Light or dark before the first paint
│           └── views/                           landing, auth, dashboard, tickets, ticket-form, ticket-detail, users, profile,
│                                                admin, pipeline (run history, run detail, rejected rows)
├── src/app/ui/client.py, ui/streamlit_app.py    Module 16: the Streamlit UI's API client and its screens
├── src/app/reasoning.py                         Module 17: label, time split, features, baselines
├── src/app/ml/                                  Modules 18-19: features, pipeline, tracking, train, evaluate, serve
├── src/app/api/scoring.py, api/assistant.py     Modules 19 and 21: POST /api/v1/tickets/score, /api/v1/assistant/ask
├── src/app/llm/                                 Modules 20-21: chunking, search, rag, client, evals, tools, agent,
│                                                guardrails, gateway, tracing, ollama_chat, mcp_server, mcp_client
├── data/history/, data/handbook/, data/golden.jsonl   Model history, the assistant's handbook, golden questions
├── docs/problem-card.md                         The model's problem card (Module 17)
│
├── prompts/, models/registry.json               The assistant's prompt versions; the model registry
├── monitoring/, incidents/, deploy/             Drift data, an incident log, IAM policy and alert rules (Modules 27-29)
├── tools/                                       mock_api (Module 11), linters, release, backup, incident and drift tools
├── tests/                                       pytest: course safety net (Module 5) + API, security, migrations, pipeline, UI wiring
├── e2e/                                         Browser tests (Playwright + axe-core), run apart from tests/: `uv run --group e2e pytest e2e`
└── checks/                                      The course's self-checkers, checkpoint.py and review_v02.py (see checks/README.md)
```

Generated at run time and never committed (`data/stage/runs/` holds each pipeline run's checkpoint files): `db/`, `reports/`, `state/`, `data/landing/`, `data/stage/`,
`data/quarantine/`, `data/*_validated.csv`, `.venv/`, `.env`.

## 4. Request flow example: changing a ticket's status

1. The browser sends `PATCH /api/v2/tickets/T-104` with `{"status": "pending"}` and the bearer token.
2. `middleware.py` gives the request an ID, refuses a body over `MAX_BODY_BYTES` (413), and logs it when it finishes.
3. FastAPI validates the body against `TicketPatch` (unknown fields or values are a 422).
4. `security.current_user` (through `deps.SignedIn`) decodes the token, loads the account from the
   database, and refuses deactivated accounts and tokens issued before the last logout (401).
5. `TicketService.update` loads the ticket, applies the permission rules (a regular user may not change a
   status; 403), and inside one transaction updates the row and writes one activity entry per changed field.
6. The router returns the updated ticket as `TicketDetail`. Any `AppError` becomes the standard error body.

## 5. Security design (OWASP Top 10:2025, as taught in Module 15)

| Risk | Control |
| --- | --- |
| A01 Broken access control | Every endpoint declares a role; services check ownership (regular users reach only their own tickets); the role is read from the database on every request, so a demotion applies immediately |
| A02 Security misconfiguration | No default secret: the app refuses to issue tokens without a 32+ character `JWT_SECRET`; security headers and a strict Content-Security-Policy for the UI |
| A04 Cryptographic failures | PBKDF2-SHA256 with 200,000 iterations and a random salt per password; constant-time comparison; HS256 tokens that expire after 30 minutes |
| A05 Injection | SQLAlchemy Core with bound parameters everywhere; `LIKE` wildcards in searches are escaped; the UI writes text with `textContent`, never `innerHTML` |
| A07 Authentication failures | The same message for unknown users and wrong passwords; failed logins are limited (429 with `Retry-After`); logout and password changes revoke earlier tokens |
| A10 Mishandling exceptional conditions | One error handler turns unexpected errors into a 500 with no internal details, and logs them with the request ID |
