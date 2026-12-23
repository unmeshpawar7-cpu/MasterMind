# Module implementation plan: Ticket Management System

This plan maps every concept from Modules 4 to 21 of the *Zero to Production* programme onto the
Ticket Management System (the programme's "Support ticket triage" app, Option 2 of the Day 1 vote).
It was written after reviewing all course material for those modules and before any code was written;
the **Status** column was updated at the end with the evidence that each part works. Module 3's record
model is used as a dependency throughout.

A later review (see [gap-analysis.md](gap-analysis.md)) joined the data modules into one
ticket pipeline, `app.etl`, which feeds the application. [../logic.md](../logic.md) explains how every part works.

## 1. What was reviewed

| Source | Modules | Notes |
| --- | --- | --- |
| Lesson decks (PDF) | 4, 5, 6, 7, 8, 11, 12, 13, 14, 15 | Concepts, live-coding steps, checkpoint answers |
| Hands-on lab toolkits (PDF) | 4, 5, 9, 10, 11, 12, 13, 14, 15 | Participant handouts, definitions of done, model solutions, common mistakes |
| Lab kits (`moduleN-lab-kit/README.md` + `ticket/` starter and solution) | 4 to 15 | The ticket app's code, data, SQL and self-checkers |
| Programme proposal | all | Stack (Python 3.12, uv, PostgreSQL, SQLAlchemy + Alembic, pandas/Polars, FastAPI, Pydantic, pytest), release plan, the ticket app's description |
| Module 2 and 3 kits | dependencies | `src/app/config.py` (Module 2) and `src/app/models.py`, `sample_data.py` (Module 3) are imported by Module 4 onwards |

Gaps in the material, recorded rather than guessed around:

- Modules 9 and 10 have a lab toolkit but no lesson deck; Modules 6, 7 and 8 have a lesson deck but no
  toolkit. In each case the kit README and the ticket solution code cover the lab completely.
- No module between 4 and 15 teaches a user interface. The proposal places "Python UI (Streamlit / HTMX)"
  and front-end integration in Module 16, which was not provided. The UI in this project is therefore
  **additional functionality** (see section 4).

## 2. Module-by-module plan

Status legend: **Implemented** = code written and verified by the module's own self-checker and/or the
project's test suite (evidence in section 6).

### Module 4 · Functions, modules and file handling

| | |
| --- | --- |
| Concepts | Functions with type hints and defaults; closures; decorators with `functools.wraps`; packages and imports (`src/` layout); `python -m`; virtual environments and **uv** (`pyproject.toml` + `uv.lock`); `pathlib`; CSV and JSON I/O |
| In the TMS | The project is a uv package (`src/app`). `loaders.py` reads tickets from CSV or JSON (`read_rows` chooses by suffix), turns rows into `Ticket` records, and writes `reports/summary.json`. `make_status_filter` (closure) and `@timed` (decorator) are used by the loader. `python -m app.cli data/tickets.csv` runs it end to end |
| Files | `pyproject.toml`, `uv.lock`, `src/app/loaders.py`, `src/app/cli.py`, `data/tickets.csv`, `data/tickets.json`, `checks/check_loaders.py` |
| Depends on | Module 3 model (`src/app/models.py`, `sample_data.py`), Module 2 `config.py` |
| Status | Implemented |

### Module 5 · Testing, debugging and foundation checkpoint

| | |
| --- | --- |
| Concepts | pytest discovery, arrange/act/assert, fixtures in `conftest.py`, `parametrize`, `tmp_path`, `caplog`; reading stack traces; `breakpoint()`; logging levels with `logging.getLogger(__name__)` and `LOG_LEVEL` |
| In the TMS | `tests/` holds the Module 5 safety net (models, loaders, digest, logging) plus the new suites for the API, security, services, pipeline and UI wiring. The daily digest (`digest.py`) is fixed and tested. The loader logs one WARNING per rejected row and INFO for loads; the API logs every request with a request ID (middleware) |
| Files | `tests/conftest.py`, `tests/test_models.py`, `tests/test_loaders.py`, `tests/test_digest.py`, `tests/test_logging.py`, `src/app/digest.py`, `src/app/api/middleware.py`, `checks/check_tests.py`, `checks/check_gate1.py` |
| Depends on | Module 4 |
| Status | Implemented |

### Module 6 · SQL retrieval and aggregation

| | |
| --- | --- |
| Concepts | `SELECT … WHERE … ORDER BY … LIMIT`; `GROUP BY` / `HAVING`; CTEs; window functions (`RANK() OVER`, running totals) |
| In the TMS | `db.py` builds a SQLite playground from `data/tickets_db.csv`; `query.py` runs SQL files. Seven questions in `sql/q1…q7`. The same skills drive the **dashboard**: counts per status and priority with `GROUP BY`, written in SQLAlchemy Core |
| Files | `src/app/db.py`, `src/app/query.py`, `sql/q1_attention.sql` … `sql/q7_running_total.sql`, `data/tickets_db.csv`, `src/app/api/services/dashboard.py`, `src/app/api/repositories/tickets.py`, `checks/check_sql.py` |
| Depends on | Module 4 loader |
| Status | Implemented |

### Module 7 · Data modelling and database changes

| | |
| --- | --- |
| Concepts | ERDs, normalisation, primary and foreign keys, `NOT NULL`, `UNIQUE`, `CHECK`; SQLAlchemy Core tables with a naming convention; **Alembic** migrations (autogenerate, upgrade, downgrade, check); indexes and query plans; backward-compatible changes (expand → fill → switch → contract) |
| In the TMS | `schema.py` is the single source of truth for every table: `customers`, `tickets`, `worklogs`, and the new `users`, `categories`, `ticket_comments`, `ticket_activity`. Every change is a reversible migration. The ticket-management columns are added the backward-compatible way: optional, or required with a server default, so Module 7's loader and Module 12's pipeline keep working unchanged. `plan.py` shows the status/opened_on index being used |
| Files | `src/app/schema.py`, `src/app/database.py`, `src/app/load.py`, `src/app/plan.py`, `alembic.ini`, `migrations/`, `checks/check_schema.py`, `checks/check_migrations.py` |
| Depends on | Module 6 data, Module 2 `.env` handling |
| Status | Implemented |

### Module 8 · SQL joins and reconciliation

| | |
| --- | --- |
| Concepts | Inner, left (anti), full outer and self joins; `NOT EXISTS`; normalised keys; tolerances; fuzzy name matching (`SequenceMatcher`); exception reports |
| In the TMS | Tickets are reconciled against a second source, **work logs** (`worklogs` table, third migration). `reconcile.py` writes `reports/exceptions.csv` with 13 exceptions in six categories. Joins are used throughout the API (ticket ↔ customer ↔ category ↔ reporter ↔ assignee) |
| Files | `src/app/load_sources.py`, `src/app/reconcile.py`, `src/app/sql.py`, `sql/recon/r1…r6`, `data/worklogs.csv`, `migrations/versions/*_add_worklogs.py`, `checks/check_recon.py` |
| Depends on | Module 7 schema and migrations |
| Status | Implemented |

### Module 9 · Python data transformation

| | |
| --- | --- |
| Concepts | pandas: reading everything as text, tidying, typed parsing, de-duplication, rejecting with reasons; pivot, group, monthly totals; the same question in SQL; vectorised vs loop; Polars |
| In the TMS | `clean.py` turns the messy helpdesk export (47 rows) into 30 clean rows plus `reports/rejected.csv`; `transform.py` writes three reports and proves pandas, SQL and Polars agree |
| Files | `src/app/clean.py`, `src/app/transform.py`, `data/raw/tickets_export.csv`, `data/tickets_clean.csv`, `sql/transform/party_totals.sql`, `checks/check_clean.py`, `checks/check_transform.py` |
| Depends on | Module 6 data (the clean result must equal it) |
| Status | Implemented |

### Module 10 · Data contracts and quality checks

| | |
| --- | --- |
| Concepts | A human contract (parties, schema, thresholds, change rules); row rules in **Pydantic** (`Field`, `Literal`, `field_validator`); table rules in **Pandera**; quarantine; completeness, validity, uniqueness, freshness; a quality gate |
| In the TMS | `contracts/tickets.md` is the agreement with the helpdesk export. `ingest.py` runs clean → contract → quarantine → gate on the daily batch. The same rules (ID pattern, 1–100 character customer, non-negative hours, allowed statuses) are reused by the API's request models |
| Files | `contracts/tickets.md`, `src/app/contract.py`, `src/app/dq.py`, `src/app/ingest.py`, `data/raw/tickets_batch_2026-12-15.csv`, `checks/check_contract.py` |
| Depends on | Module 9 cleaner |
| Status | Implemented |

### Module 11 · Ingestion from files and APIs

| | |
| --- | --- |
| Concepts | Landing zone; load each file once by SHA-256 checksum and a manifest; REST pagination; bearer tokens from the environment; retries with exponential backoff and `Retry-After`; fail fast on 4xx; incremental loads with a watermark moved only after the write |
| In the TMS | `sources.py` and `pull.py` land inbox files and pull the helpdesk API page by page; `tools/mock_api.py` is the local helpdesk API |
| Files | `src/app/sources.py`, `src/app/pull.py`, `tools/mock_api.py`, `data/inbox/`, `data/api/`, `.env.example`, `checks/check_ingest.py` |
| Depends on | Module 10 (what lands is checked next) |
| Status | Implemented |

### Module 12 · Rerunnable pipelines and recovery

| | |
| --- | --- |
| Concepts | Idempotency; newest version per ID; upserts (`ON CONFLICT DO UPDATE`); one transaction per load; checkpoints per step; recording failures with exit codes; resuming; backfills oldest first |
| In the TMS | `pipeline.py` moves landed changes into the `tickets` table: extract → transform → load (upsert) → report, with state in `state/runs/`. Upserts touch only the columns the source owns, so ticket-management fields (title, priority, assignee …) survive every rerun. The ticket pipeline `app.etl` applies the same ideas to every feed, with the Module 9–10 checks before the load. Its checkpoints and run log live in the database (`pipeline_runs`, `pipeline_rejections`), and failed runs can be resumed |
| Files | `src/app/pipeline.py`, `src/app/etl/`, `data/kit/tickets_api.csv`, `checks/check_pipeline.py`, `tests/test_v1_and_data_layer.py`, `tests/test_etl.py` |
| Depends on | Module 11 landing file, Module 7 schema |
| Status | Implemented |

### Module 13 · Integrated data delivery checkpoint

| | |
| --- | --- |
| Concepts | Gate 2: a timed individual SQL lab, and the squad's v0.2 pipeline review (tests, contract and gate, ingestion, pipeline, safe reruns and crash recovery, repository hygiene) |
| In the TMS | `checks/review_v02.py` runs against this project. The SQL lab is an individual, timed assessment whose answer key is facilitator-only, so it is deliberately **not** reproduced here; its skills (joins, anti-joins, subqueries, reconciliation) are exercised by Modules 6 and 8 and by the dashboard queries |
| Files | `checks/review_v02.py` |
| Depends on | Modules 10, 11, 12 and the test suite |
| Status | Implemented |

### Module 14 · HTTP and API implementation (Python)

| | |
| --- | --- |
| Concepts | REST design (nouns in paths, verbs in methods); honest status codes (200, 201 + `Location`, 400, 404, 409, 422); FastAPI routing; Pydantic request/response models with `extra="forbid"`; pagination (`limit`/`offset`/`next_offset`); filters as validated query parameters; one error shape; the OpenAPI contract; versioning (v1 keeps its promises, v2 side by side); async basics |
| In the TMS | **v1** (`/api/v1/tickets`) is the course contract, unchanged and checked by `checks/check_api.py`. **v2** (`/api/v2/...`) is the full ticket management API (users, tickets, comments, categories, dashboard, activity), added side by side as Module 14's versioning rule requires. Every error from either version uses `{"error": {"code", "message", "details"}}`. `/docs` and `/openapi.json` publish the contract |
| Files | `src/app/api/main.py`, `src/app/api/v1.py`, `src/app/api/v2/` (routers, `schemas.py`), `src/app/api/errors.py`, `src/app/api/middleware.py`, `src/app/api/store.py`, `docs/api-spec-v1.md`, `../api.md`, `checks/check_api.py` |
| Depends on | Module 10 rules, Module 6 data |
| Status | Implemented |

### Module 15 · Persistence and access boundaries

| | |
| --- | --- |
| Concepts | The repository pattern; SQLAlchemy Core joins; one transaction per change; swapping the store; authentication vs authorisation (401 vs 403); salted, slow password hashes (PBKDF2); JWT bearer tokens that expire; role-based access with a role ladder; OWASP Top 10:2025 (A01, A02, A04, A05, A07, A10); stretch tasks: admin role with DELETE, failed-login limiting (429), paging in SQL |
| In the TMS | Repositories hide all SQL. Users live in the database (registration, profiles, admin management); `config/users.json` provides bootstrap accounts. Roles form a ladder `user < viewer < clerk < admin`. Every endpoint declares its role; ownership rules restrict regular users to their own tickets. Logout and password changes revoke earlier tokens server-side. Failed logins are rate-limited. SQL is always parameterised |
| Files | `src/app/api/repository.py`, `src/app/api/repositories/`, `src/app/api/security.py`, `src/app/api/permissions.py`, `src/app/api/services/` (including `login_limiter.py`), `config/users.json`, `checks/check_access.py` |
| Depends on | Module 14 API, Module 7 schema |
| Status | Implemented |

### Module 16 · Application integration and interface literacy

| | |
| --- | --- |
| Concepts | The UI as one more API client; logging in and sending the bearer token; paging with `limit`/`offset`/`next_offset`; turning the error shape into one sentence (`UiError`); Streamlit's rerun model and `st.session_state`; showing only what a role may do (the API still decides); CORS for browser apps on other origins; reading React and Angular |
| In the TMS | `ApiClient` logs in at `/token`, pages `/api/v1/tickets`, creates tickets and maps 401/403/409/422/other answers to sentences. The Streamlit app has login, browse (status filter, Previous/Next) and create (clerks and admins) screens. `create_app` adds `CORSMiddleware` with origins from `CORS_ORIGINS` (default `:5173`, `:4200`), methods GET/POST/PATCH and headers Authorization/Content-Type. The reading worksheet is filled in |
| Files | `src/app/ui/client.py`, `ui/streamlit_app.py`, `src/app/api/main.py` (CORS), `src/app/config.py` (`cors_origins`), `docs/course/module-16-reading/`, `checks/check_ui.py` |
| Depends on | Modules 14 and 15 (v1 API, tokens, roles) |
| Status | Implemented; `checks/check_ui.py` 7 of 7 |

### Module 17 · Data reasoning and model literacy

| | |
| --- | --- |
| Concepts | A yes/no question about the future; the label and the moment of prediction; features known at that moment; leaks; class imbalance; splitting by time; baselines (always 0, a one-line rule); accuracy vs precision and recall; recall by group; the problem card; when not to use ML |
| In the TMS | The question is "will this ticket miss its response deadline (SLA)?", label `breached_sla`, on the course's 600-row history. `app.reasoning` gives the label rate (13.7%), a time split (435/165), six leak-free features (`resolution_hours` is the leak), both baselines and recall by channel. The problem card and both activities are filled in |
| Files | `src/app/reasoning.py`, `data/history/tickets_history.csv`, `docs/problem-card.md`, `docs/course/module-17-activities/`, `checks/check_reasoning.py` |
| Depends on | Module 9 (pandas) |
| Status | Implemented; `checks/check_reasoning.py` 7 of 7 |

### Module 18 · Predictive blueprint development

| | |
| --- | --- |
| Concepts | One feature definition for training and serving; a scikit-learn Pipeline (impute, scale, one-hot, model); train/validation/holdout by date; candidates from simple to flexible; a leaderboard by average precision; experiment tracking with MLflow; a champion that must beat the rule's recall |
| In the TMS | `add_features` adds `hours_per_attachment` and `long_queue`. Four candidates (always 0, logistic regression, decision tree depth 4, random forest 200 trees) are logged to MLflow (`mlflow.db`). The champion, logistic regression (validation recall 0.857 against the rule's 0.524), is saved as `models/champion.joblib` with `champion.json` |
| Files | `src/app/ml/features.py`, `pipeline.py`, `tracking.py`, `train.py`, `checks/check_model.py`; `mlflow.db` and `models/` are ignored by Git |
| Depends on | Module 17 |
| Status | Implemented; `checks/check_model.py` 7 of 7 |

### Module 19 · Model evaluation and deployment

| | |
| --- | --- |
| Concepts | Time-based cross-validation; one look at the holdout; calibration and the Brier score; permutation feature impact; explaining one score; fairness by group; the same `score_frame` for batch and real-time scoring; a login-protected scoring endpoint |
| In the TMS | `app.ml.evaluate` reports four time folds (mean 0.312), holdout recall 0.917 against the rule's 0.542, calibration in five bands, feature impact and recall by channel, and saves `models/final.joblib`. `app.ml.serve` scores a CSV; `POST /api/v1/tickets/score` (viewers and above) scores one ticket: 401 without login, 422 on bad input, 503 when no model is deployed. The MasterMind AI chat's SLA-risk tool calls it |
| Files | `src/app/ml/evaluate.py`, `src/app/ml/serve.py`, `src/app/api/scoring.py`, `src/app/web/js/assistant-tools.js`, `checks/check_eval.py` |
| Depends on | Module 18; Module 15 (roles) |
| Status | Implemented; `checks/check_eval.py` 7 of 7 (on a scratch database, see section 5) |

### Module 20 · LLM blueprint design and evaluation

| | |
| --- | --- |
| Concepts | Chunking (80 words, 15-word overlap, title in front); BM25 keyword search plus vector search fused with reciprocal rank fusion; a system prompt that only allows the given extracts; a JSON answer validated by Pydantic with one retry and a safe fallback; one client for several providers; golden-set evals (hit rate, citations, keywords, faithfulness, an LLM judge); comparing blueprints |
| In the TMS | The support handbook (`data/handbook/`, six documents, 12 chunks) answers policy questions. Retrieval hit rate is 1.0 at k=3. The provider comes from `LLM_PROVIDER` (`offline` by default, `anthropic` or any OpenAI-compatible server); keys stay in `.env` |
| Files | `src/app/llm/chunking.py`, `search.py`, `rag.py`, `client.py`, `evals.py`, `ask.py`, `data/handbook/`, `data/golden.jsonl`, `checks/check_llm.py` |
| Depends on | Module 2 (configuration) |
| Status | Implemented; `checks/check_llm.py` 7 of 7 with the offline stand-in |

### Module 21 · LLM deployment and integration checkpoint

| | |
| --- | --- |
| Concepts | Tool use: the model asks, our code checks the arguments and runs read-only tools; an agent loop with a step limit and a safe way out; MCP; prompt injection (direct and indirect); removing personal data before the model and the log; output checks; a gateway that routes, caches, meters cost and enforces a daily budget; p95 latency; traces with the prompt version; the assistant in the live app |
| In the TMS | Three tools over the live tickets and the handbook (`count_by_status`, `get_record`, `search_handbook`), also served over MCP. The agent stops after 4 steps or a non-JSON reply. Injections are refused (400), emails, phones, card and PAN numbers are redacted, and answers are checked for the system prompt, secrets and personal data. The gateway routes small/strong, caches repeats at no cost and stops at `LLM_DAILY_BUDGET` (429). Every question leaves a redacted trace line. `POST /api/v1/assistant/ask` (viewers and above) and the MasterMind AI chat's Ask assistant tool use it |
| Files | `src/app/llm/tools.py`, `agent.py`, `guardrails.py`, `gateway.py`, `tracing.py`, `mcp_server.py`, `mcp_client.py`, `prompts/agent_v1.txt`, `agent_v2.txt`, `src/app/api/assistant.py`, `checks/check_assistant.py`, `checks/checkpoint.py` |
| Depends on | Module 20; Module 15 (roles); the v1 store |
| Status | Implemented from the course's Module 21 kit (first written from the slides, before the kit existed, then aligned with it). The kit's `checks/check_assistant.py` 7 of 7 and `checks/checkpoint.py` 8 of 8, unmodified, with the offline stand-in. Added for this project: the five statuses and 4-digit IDs, only real handbook sources kept, two more injection phrasings, the real JWT secret and the system prompt refused in answers, a budget per UTC day, a bounded cache, a thread lock and `GET /api/v1/assistant/usage` for admins |

### Modules 22-30 · specs, agents, containers, cloud, observability, releases, incidents

Each module's ticket solution from the course kit was copied in, then adapted where this application differs. Files
that already existed were merged by hand.

| Module | In the TMS | Checker |
| --- | --- | --- |
| 22 Spec-driven development | `docs/api-spec-v1.md` gains Out of scope and Open questions (written for this repository); `tests/acceptance/`; tasks T1-T4; `AGENTS.md` rewritten for this repository; `tools/spec_lint.py`, `tools/pack_task.py` | `checks/check_spec.py` 7/7 |
| 23 Agent implementation and spec checkpoint | `GET /api/v1/tickets/summary` from `docs/specs/summary.md`; tasks T5-T6; review and rubric. Spec refined for version 2's `pending` and `closed` statuses (they made the counts miss the total on live data) | `checks/check_summary.py` 7/7 |
| 24 Unfamiliar code | `app/aging`, discovery map, impact analysis, characterization (golden) tests, CR-24 | `checks/check_change.py` 7/7 |
| 25 Capstone | `app/notices`, CR-31 worked example from the kit (individual work: each person writes their own) | `checks/check_capstone.py` 7/7 |
| 26 Containers | `Dockerfile` (two stages, non-root, healthcheck; installs exactly the locked dependencies and runs our code from `src/` on `PYTHONPATH`), `.dockerignore`, `compose.yaml`, scan record | `checks/check_container.py` 3/7 here (no Docker); CI runs the rest |
| 27 Cloud and environments | `app/settings.py` (`read_secret`, `database_url`), wired into `security.py` and `database.py`; `db_roles.py`; staging compose; IAM policy; environments map | `checks/check_cloud.py` 5/7 here; CI runs the rest |
| 28 Observability | `app/observability.py` (JSON logs, request and trace IDs, `/metrics`, spans) merged with our middleware so each request has one ID and one log line; alerts, diagnosis, drift and monitoring plan | `checks/check_obs.py` 7/8 here; CI runs the rest |
| 29 Release, rollback, recovery | router, release plan, recovery, registry and challenger; the expand migration adds `customers.priority` (tickets already had a priority) on top of this repository's chain | `checks/check_release.py` 5/8 here; CI runs the rest |
| 30 Incident checkpoint | runbook, templates, incident and drift-incident tools | `checks/check_incident.py` 2/6 until each person does their timed incident; not run in CI |

## 3. Dependencies between modules

```
M2 config ─┐
M3 model ──┴─► M4 loader ─► M5 tests/logging ─► M6 SQL ─► M7 schema + migrations ─► M8 reconciliation
                                                   │              │
                                                   ▼              ▼
                                   M9 clean/transform ─► M10 contract ─► M11 ingestion ─► M12 pipeline ─► M13 review
                                                                │                               │
                                                                ▼                               ▼
                                                       M14 API (rules from M10) ─────► M15 persistence + access
                                                                                                │
                                                                                                ▼
                                                                      Ticket management (v2 API + UI)
                                                                                                │
                      M16 UI client + CORS ◄── v1 API ──► M19 scoring endpoint ◄── M18 model ◄── M17 reasoning
                                                   └────► M21 assistant (tools, guardrails, gateway) ◄── M20 RAG
```

## 4. Requested features and where they come from

| Requested feature | Module basis | Scope |
| --- | --- | --- |
| Registration, login, logout, secure authentication | 15 (passwords, JWT) | Login is Module 15. Registration, logout (token revocation) and profiles extend it |
| Role-based access control, admin and regular roles | 15 (roles, admin stretch task) | Extends the course ladder with `user` (regular) |
| Create, view, update tickets | 14, 15 | v1 is the course; v2 adds title, description, priority, category, assignment |
| Delete tickets with authorisation | 15 stretch task 1 (admin-only DELETE, 204) | v2 |
| Assign tickets | 15 (roles), 7 (foreign keys) | Extension |
| Statuses Open, In Progress, Pending, Resolved, Closed | 7 (CHECK constraints, safe changes) | Course has 3; expanded by migration (decision 1) |
| Priorities Low, Medium, High, Critical | 7 | Extension, added by migration |
| Categories | 7 (normalisation, foreign keys) | Extension |
| Search and filter | 6, 14 (filters as query rules), 15 stretch 3 (paging in SQL) | Extension |
| Comments with timestamps, conversation history | 7, 15 | Extension |
| Activity tracking | 7, 12 (one transaction), 15 | Extension |
| Dashboard | 6 (GROUP BY), 14 | Extension |
| Admin: manage users, categories, priorities; monitor activity | 15 | Extension |
| Front-end screens | **none in 4–15** (Module 16 in the proposal) | **Additional functionality**: static HTML, CSS and JavaScript served by the API, no build step and no framework |

## 5. Ambiguities and the decisions taken

1. **Statuses.** The course allows `new`, `in_progress`, `resolved`; the request asks for Open, In Progress,
   Pending, Resolved, Closed. Renaming `new` to `open` would break the v1 contract and the data contract,
   which Module 14's versioning rule forbids. Decision: the database allows five values
   (`new`, `in_progress`, `pending`, `resolved`, `closed`), and `new` is displayed as **Open**. The
   external data contract (Module 10) stays at its three values.
2. **Roles.** The course has `viewer` and `clerk` (plus `admin` as a stretch task); the request asks for
   admin, regular user and support agent. Decision: one ladder `user (1) < viewer (2) < clerk (3) < admin (4)`.
   The UI labels `clerk` as **Support agent**. Regular users see and act on their own tickets only.
3. **Where users live.** Module 15 keeps users in `config/users.json`, which cannot support registration or
   admin management. Decision: a `users` table. `config/users.json` remains the file of bootstrap accounts:
   an account listed there is created in the database by `python -m app.seed` or on its first login.
   Users are deactivated, never deleted, so a bootstrap account cannot come back after removal.
4. **Logout with stateless tokens.** Module 15's tokens carry exactly `sub`, `role`, `iat`, `exp`
   (enforced by `checks/check_access.py`), so there is no token ID to revoke. Decision: each user has
   `tokens_valid_after`; logout and password changes move it to now, and older tokens get 401.
5. **Ticket IDs.** v1 clients and the helpdesk source use IDs matching `^T-\d{3}$` (the data contract's
   rule). Decision: v2 generates IDs from `T-1000` upwards, a range neither of them can use, so the
   pipeline can never overwrite a ticket raised in the application. A number is never reused after a
   delete, because the activity log keeps the deleted ticket's history.
6. **Fields absent from the course data** (title, description, priority, category, reporter, assignee).
   Decision: added as optional columns, or required with a server default (`priority = medium`), so imported
   tickets stay valid. Tickets that arrive through the pipeline have no title; the UI shows
   "Untitled ticket" for them.
7. **Customer on user-created tickets.** Every ticket belongs to a customer (Module 7 foreign key). Decision:
   v2 accepts an optional `customer`; when it is left out, the reporter's full name (or username) is used.
8. **"Manage priorities".** Priorities are a fixed scale enforced by a `CHECK` constraint. Decision: support
   agents and admins change a ticket's priority; the scale itself is not editable.
9. **Ticket assignments.** Decision: the current assignee is a column on `tickets`; the history of
   assignments is kept in `ticket_activity`. Only support agents and admins can be assignees.
10. **Two writers.** The pipeline (Module 12) overwrites `customer`, `estimate_hours`, `opened_on` and `status`
    of imported tickets from the source, and does not write activity entries; v1 writes (Module 14/15) do not
    write activity entries either. Both are kept as the course defines them and documented as limitations.
11. **Course workflow checks.** Some checker lines test the classroom workflow (Gate 1 branch name, committed
    work, files tracked by Git). They depend on how the repository is used, not on the code, and are reported
    separately in section 6.
12. **Contract owners.** Module 10 asks for named owners in `contracts/tickets.md`. Real people cannot be
    invented, so the contract names the roles (helpdesk platform owner, repository maintainers, product
    owner); the names are filled in when the system is adopted.
13. **Course module code inside the project.** The course solutions carried `# TODO n` instruction comments
    from the starter files. They were removed (the code under them was already complete), because the
    project rules forbid TODO comments; the checkers' own `[TODO]` output labels are unchanged.

## 6. Verification evidence

All results below were produced on 18 December 2026 on Windows 11 with Python 3.12.16 (uv 0.13.16).

### Course self-checkers (unmodified, run from the repository root)

| Module | Checker | Result |
| --- | --- | --- |
| 3 (dependency) | `checks/check_models.py` | 5 of 5 |
| 4 | `checks/check_loaders.py` | 7 of 7 |
| 5 | `checks/check_tests.py` (runs the whole suite, also against planted bugs) | 7 of 7 |
| 5 | `checks/check_gate1.py` | 5 of 7: all code checks pass; the two open lines are Git workflow (a `gate1-<name>` branch, committed work) |
| 6 | `checks/check_sql.py` | 7 of 7 |
| 7 | `checks/check_schema.py`, `checks/check_migrations.py` (includes `alembic check` and downgrade/upgrade) | 7 of 7 each |
| 8 | `checks/check_recon.py` | 7 of 7 |
| 9 | `checks/check_clean.py`, `checks/check_transform.py` | 7 of 7 each (Windows needs `PYTHONUTF8=1` for `check_clean`'s ₹ output) |
| 10 | `checks/check_contract.py` | 7 of 7 |
| 11 | `checks/check_ingest.py` | 7 of 7 |
| 12 | `checks/check_pipeline.py` | 7 of 7 |
| 13 | `checks/review_v02.py` (Gate 2 review) | 10 of 10, PASS, including the hygiene line with the project committed on branch TEST1 (no state, landing, stage, reports, databases or tokens tracked) |
| 14 | `checks/check_api.py` | 7 of 7 |
| 15 | `checks/check_access.py` | 7 of 7 |
| 16 | `checks/check_ui.py` (starts its own API and drives the Streamlit app) | 7 of 7 |
| 17 | `checks/check_reasoning.py` | 7 of 7 |
| 18 | `checks/check_model.py` | 7 of 7 |
| 19 | `checks/check_eval.py` | 7 of 7 with `DATABASE_URL` pointing at a scratch database: it signs in as the training account `vera` on the default database, and this app accepts training accounts only while the database holds nothing else (on `db/dev.db`, with the team's accounts, its TODO 6 line fails) |
| 20 | `checks/check_llm.py` | 7 of 7 (always the offline stand-in) |
| 21 | `checks/check_assistant.py`, `checks/checkpoint.py` (written for this project; no course kit exists) | 7 of 7 and 8 of 8, offline stand-in |

### Project test suite

`uv run pytest`: **138 passed** on SQLite, and **138 passed** with `TEST_DATABASE_URL` pointing at a
PostgreSQL 18 database. The pipeline suites (`test_etl.py`, `test_api_pipeline.py`) cover:
- CSV, JSON and API sources; duplicates, contract and business-rule rejections with reasons
- the quality gate (feed and strict)
- skipping already-loaded content, and forced reruns that change nothing
- retry after a transient database error; a crashed load that writes nothing, then resume
- a changed source refused on resume; reconciliation failures; the command line
- admin-only access, path checks and resume through the API
- dashboard analytics compared with the database

The earlier suites cover registration, login, logout and token revocation, password
change, login limiting, roles and ownership, ticket CRUD, search, filters, sorting and paging, assignment,
comments, activity history, dashboards, admin user and category management, the v1 contract, pipeline
compatibility, seeding, migrations (upgrade, `alembic check`, downgrade with data, upgrade again), error
shapes and security headers, and the UI wiring (modules exist, no HTML injection points, strict CSP).

### Database

Migrations were run on SQLite and on PostgreSQL 18:
1. `upgrade head`, then `alembic check` (no differences).
2. `downgrade` to before ticket management (new statuses folded), then `downgrade base`.
3. `upgrade head` again, then `app.load` and `app.seed`.

The pipeline migration (`2f1116692cbf`) was also downgraded and upgraded again on both. On PostgreSQL,
`alembic upgrade base:head --sql` now prints the full script.

### Running application and browser walk-through

The server was started with `uv run uvicorn app.api.main:app` on the seeded development database. A
scripted browser session (Playwright driving Microsoft Edge, run from a throwaway environment and not part
of the project) completed these flows with no script errors:

- Sign-in validation and a wrong password.
- As a requester: dashboard, creating a ticket (validation, then success), commenting, editing.
- As a support agent: "Assign to me", a status change, the history tab, search and filters on the
  ticket list, and the dashboard.
- As an admin: the admin dashboard, adding a category, changing a user's role there and back, deleting
  a ticket, and the deleted ticket's history in the activity monitor.
- Registration with validation, then a password change.
- A 390 px mobile layout.

The only failed request in the final run was the deliberate wrong password.

A second scripted session checked the pipeline screens and analytics on the development database. It completed with no
console errors and no failed requests:
- As an admin: the dashboard's ticket analytics, and the Pipeline page with its tiles, rule summary and run history.
- Running a source from the form, then the run page (stages, log, data quality, reconciliation).
- A blocked run, filtered to its duplicate rows.
- Resuming a failed run.
- The Pipeline link hidden from a support agent.
- The page at 390 px with no sideways scrolling.

It found two UI defects, both fixed:
- A request answered after a new sign-in could clear the new session (`api.js` now compares tokens).
- A resume that finished after the user left the page redrew over the next page (`pipeline.js` now checks the route is still current).

### Not verified

- Concurrency under load: the login limiter is per process, and simultaneous ticket creation relies on
  the primary key plus a retry.
- The UI in browsers other than Microsoft Edge (Chromium).
- Pipeline feeds much larger than the course files, and two pipeline runs at the same time.
