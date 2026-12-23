# AGENTS.md: how to work in this repository

Read by coding agents (Devin, Claude Code, Codex and others) and by new squad members. Keep it short and true.

## Project

The Ticket Management System: Python 3.12, managed with uv. A FastAPI app serves two APIs and a browser UI:

- `/api/v1/tickets`: the course contract, specified in docs/api-spec-v1.md (Modules 14, 15, 22, 23).
- `/api/v2/...`: ticket management (accounts, tickets, comments, categories, dashboards, SLA, the data pipeline).
- `/app/`: the web UI, plain ES modules with no build step.

SQLite (db/dev.db) in development, PostgreSQL in staging and production. The schema changes only through Alembic migrations.

## Commands

- Set up: `uv sync`, then `uv run alembic upgrade head && uv run python -m app.seed`
- All tests: `uv run pytest -q` (on PostgreSQL: set `TEST_DATABASE_URL`)
- Acceptance tests for API v1: `uv run pytest tests/acceptance -v`
- Browser tests: `uv run --group e2e pytest e2e -q`
- Lint: `uvx ruff check --select F,E711,E712,E9 src tests e2e tools ui migrations`
- Check the spec, tasks and this file: `uv run python checks/check_spec.py` (every module has its own `checks/check_*.py`)
- Lint the acceptance criteria: `uv run python tools/spec_lint.py docs/api-spec-v1.md`
- Pack one task as a prompt for an agent: `uv run python tools/pack_task.py docs/tasks/T2-create.md`
- Run the app: `uv run uvicorn app.api.main:app --reload`, then open <http://127.0.0.1:8000/app/>

## Layout

- src/app/api/: the web API. main.py builds the app; v1.py and summary.py hold version 1; v2/routers/ hold version 2
- src/app/api/services/ (business rules) and src/app/api/repositories/ (SQL): a v2 request goes router → service → repository
- src/app/web/: the browser UI; src/app/etl/: the data pipeline; src/app/ml/ and src/app/llm/: the SLA model and the assistant
- src/app/schema.py: every table; migrations/versions/: one Alembic file per schema change
- docs/: reference docs (architecture.md, logic.md, api.md, database.md, pipeline.md); docs/course/: course records
- docs/api-spec-v1.md: the version 1 contract; docs/specs/: feature specs; docs/tasks/: one file per task
- tests/: unit and API tests; tests/acceptance/: one test per acceptance criterion; e2e/: browser tests; checks/: the course's checkers
- Dockerfile, compose*.yaml: containers, staging and releases (Modules 26-29); docs/observability/runbook.md: incidents

## Conventions

- Type hints everywhere; Pydantic models for every request and response body.
- Every error uses the error shape in the spec: `{"error": {"code", "message", "details"}}`.
- Every dashboard number carries the ticket-list query that reproduces it (`{value, query}`).
- Migrations only expand in one release (a new nullable column); a later release contracts.
- The UI's content security policy forbids inline styles: set styles through the DOM's `style` property.
- One branch and one pull request per task: `feature/<task id>-<short name>`, for example feature/T2-create.
- Small commits with messages in the imperative ("Add the create endpoint").

## Boundaries

- Never edit docs/api-spec-v1.md, tests/acceptance/ or any check_*.py in checks/ to make a test pass: ask the squad instead.
- Never add an endpoint, field or package that the spec or the task does not ask for.
- Never commit .env, secrets/, keys, passwords, databases or data exports.
- Never let a test or a tool write to db/dev.db: tests use a temporary database.
- Never rewrite shared history: merge, never rebase or force-push.

## Done means

- The task's "Done when" command passes, and `uv run pytest -q` still passes.
- The pull request names the task and the criteria it meets, lists anything assumed, and says what an AI agent did and what a person checked.
