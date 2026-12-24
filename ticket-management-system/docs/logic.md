# How the system works

This document explains the logic of the Ticket Management System as it is implemented: for each feature, the
source files, functions and tables that carry it. Setup and commands are in [../README.md](../README.md). The reference
pages go deeper on one topic each:
- [architecture.md](architecture.md): the full folder tree and the security design
- [database.md](database.md): every column and index
- [api.md](api.md): every endpoint
- [pipeline.md](pipeline.md): running the pipeline
- [data-contracts.md](data-contracts.md): the feed rules

All paths below are under `src/app/` unless they start with another folder.

## 1. Overall architecture

One Python process serves the JSON API and the web UI; a second entry point, the pipeline, loads ticket feeds
into the same database. Both use SQLAlchemy Core against SQLite (development, tests) or PostgreSQL.

```mermaid
flowchart TB
    subgraph Browser
        UI[Web UI<br>web/js: router, views, api.js]
    end
    subgraph "API process (uvicorn app.api.main:app)"
        MW[middleware.py<br>request ID, timing, security headers]
        V1[v1.py<br>course API /api/v1]
        V2[v2/routers<br>/api/v2]
        DEP[deps.py + security.py<br>who is calling, which role]
        SVC[api/services<br>rules, permissions, one transaction per change]
        REPO[api/repositories<br>all SQL]
    end
    subgraph "Pipeline (python -m app.etl)"
        RUN[etl/runner.py<br>stages, checkpoints, retries]
        STG[etl/stages.py<br>clean, duplicates, contract, rules, gate]
        STO[etl/store.py<br>runs, rejections, upsert, reconcile]
    end
    SRC[(Feeds: data/inbox, data/landing,<br>data/raw, JSON)]
    DB[(Database<br>schema.py, migrations/)]
    UI -->|fetch + Bearer token| MW --> V1 & V2
    V2 --> DEP --> SVC --> REPO --> DB
    V1 --> DB
    V2 -->|/pipeline| RUN
    SRC --> RUN --> STG
    RUN --> STO --> DB
```

The layers have one job each:

| Layer | Files | Rule |
| --- | --- | --- |
| Routers | `api/v1.py`, `api/v2/routers/*.py` | parse and validate the request, pick the service, shape the response; no SQL |
| Schemas | `api/v2/schemas.py`, `api/v2/pipeline_schemas.py` | Pydantic models: what a request may contain and what a response looks like |
| Dependencies | `api/deps.py`, `api/security.py` | the signed-in user and the role check, built once per request |
| Services | `api/services/*.py` | business rules and permissions; each change runs in one `engine.begin()` transaction |
| Repositories | `api/repositories/*.py` | every SQL statement; each function takes an open connection |
| Pipeline | `etl/*.py` | stages are pure pandas functions; the runner owns the order and the run record; the store owns the SQL |

## 2. Folder structure (short form)

```text
ticket-management-system/
├── src/app/
│   ├── api/                 HTTP layer: main.py (app factory), v1.py, v2/ (routers, schemas),
│   │                        services/, repositories/, security.py, permissions.py, errors.py, middleware.py
│   ├── etl/                 the integrated ticket pipeline: stages.py, store.py, runner.py
│   ├── web/                 the UI: index.html, css/, js/ (views/ holds one module per screen)
│   ├── schema.py            every table; Alembic compares migrations against it
│   ├── models.py ... pipeline.py   the course modules 3-12, kept as each checker expects
│   └── seed.py              accounts, categories and demo content for development
├── migrations/versions/     one Alembic revision per schema change
├── tests/                   pytest suite (SQLite by default, PostgreSQL with TEST_DATABASE_URL)
├── checks/                  the course self-checkers
├── docs/                    this file and the other reference docs; docs/course/ holds the course records
├── contracts/tickets.md     the agreed data contract
└── data/                    sample sources; landing/, stage/, quarantine/ are generated and ignored by Git
```

## 3. Module-wise implementation

| Module | Where it lives | Used by the ticket system for |
| --- | --- | --- |
| 3 Values and control flow | `models.py` (`Ticket`, `parse_ticket`, `load_all`), `sample_data.py` | the first record type and its validation |
| 4 Functions, files | `loaders.py` (CSV and JSON loaders), `cli.py` | `app.load` reads the reference data file through it |
| 5 Testing | `tests/`, `checks/check_tests.py` | the pytest suite and its fixtures (`tests/conftest.py`) |
| 6 SQL | `db.py`, `query.py`, `sql/*.sql`; GROUP BY counts in `api/repositories/tickets.py` | dashboard counts |
| 7 Data modelling, migrations | `schema.py`, `database.py`, `load.py`, `plan.py`, `migrations/` | the tables, keys and CHECK rules; the reference load; every schema change |
| 8 Joins, reconciliation | `reconcile.py`, `load_sources.py`, `sql.py`, `sql/recon/` | customer-name matching in the pipeline |
| 9 Transformation | `clean.py`, `transform.py`, `sql/transform/` | the cleaning step of the pipeline |
| 10 Contracts, quality | `contract.py`, `dq.py`, `ingest.py`, `contracts/tickets.md` | the row contract, table contract and quality gate of the pipeline |
| 11 Ingestion | `sources.py` (inbox manifest, API client with retries and watermark), `pull.py`, `tools/mock_api.py` | landing files and API extracts that the pipeline reads; file checksums |
| 12 Rerunnable pipelines | `pipeline.py` | the upserts the pipeline loads with; the checkpoint and recovery pattern |
| 13 Gate 2 | `checks/review_v02.py` | review of the pipeline's reruns, recovery and Git hygiene |
| 14 HTTP API | `api/v1.py`, `api/main.py`, `api/errors.py` | the v1 API and the error format used by v2 |
| 15 Persistence, access | `api/security.py`, `api/repository.py`, `api/services/login_limiter.py` | tokens, roles, password hashing, login limiting |
| 16 UI integration | `ui/client.py`, `ui/streamlit_app.py`, CORS in `api/main.py` | a second client of v1; browser apps on other origins |
| 17 Data reasoning | `reasoning.py`, `docs/problem-card.md` | the SLA question, label, leak-free features and baselines |
| 18 Predictive blueprint | `ml/features.py`, `ml/pipeline.py`, `ml/tracking.py`, `ml/train.py` | the champion model, tracked in MLflow |
| 19 Evaluation, deployment | `ml/evaluate.py`, `ml/serve.py`, `api/scoring.py` | `POST /api/v1/tickets/score` and the SLA-risk form |
| 20 LLM blueprint | `llm/chunking.py`, `llm/search.py`, `llm/rag.py`, `llm/client.py`, `llm/evals.py` | handbook answers with sources |
| 21 LLM deployment | `llm/tools.py`, `llm/agent.py`, `llm/guardrails.py`, `llm/gateway.py`, `llm/tracing.py`, `prompts/`, `api/assistant.py` | `POST /api/v1/assistant/ask` and the MasterMind AI chat's Ask assistant tool |
| 22 Spec-driven development | `docs/api-spec-v1.md`, `tests/acceptance/`, `docs/tasks/`, `AGENTS.md`, `tools/spec_lint.py`, `tools/pack_task.py` | the v1 contract with testable criteria; one acceptance test per criterion |
| 23 Agent build from a spec | `api/summary.py`, `docs/specs/summary.md`, `docs/reviews/`, `docs/spec-rubric.md` | `GET /api/v1/tickets/summary`; v2's `pending` and `closed` counted so the counts add up |
| 24 Unfamiliar code | `aging/`, `docs/discovery/`, `tests/characterization/`, `tools/map_code.py` | the aging report, pinned by golden files before CR-24 changed it |
| 25 Capstone | `notices/`, `docs/capstone/`, `tests/capstone/` | the notices batch with CR-31 (the kit's worked example) |
| 26 Containers | `Dockerfile`, `.dockerignore`, `compose.yaml`, `docs/container/scan.md` | the image and the db → migrate → api stack |
| 27 Cloud, environments | `settings.py`, `db_roles.py`, `compose.staging.yaml`, `deploy/iam/`, `docs/cloud/environments.md` | `read_secret` and `database_url` used by `security.py` and `database.py`; unsafe staging and prod settings refused |
| 28 Observability | `observability.py`, `drift.py`, `deploy/observability/alerts.yml`, `docs/observability/` | one JSON log line and one request ID per request, `/metrics`, trace spans; drift report and monitoring plan |
| 29 Release, rollback | `router.py`, `release_plan.py`, `recovery.py`, `registry.py`, `challenger.py`, `compose.release.yaml`, `tools/release.py`, `tools/backup.py` | blue-green and canary releases, the `customers.priority` expand migration, backup drills, model releases |
| 30 Incidents | `docs/observability/runbook.md`, `docs/incidents/`, `tools/incident.py`, `tools/drift_incident.py` | the runbook and the solo incident and postmortem each person does |

The full mapping, with the course's own requirements, is in [course/gap-analysis.md](course/gap-analysis.md).

## 4. Users, roles and permissions

Roles form a ladder (`api/security.py: ROLES = {user: 1, viewer: 2, clerk: 3, admin: 4}`); `has_role(user, role)`
means "this role or higher". The UI calls `user` "Requester" and `clerk` "Support agent".

| Can… | Requester | Viewer | Support agent | Admin |
| --- | --- | --- | --- | --- |
| raise a ticket | ✓ | ✓ | ✓ | ✓ |
| see tickets | own | all | all | all |
| change title, description, category, priority | own, until closed | – | all | all |
| change status, assignee, customer, estimate, opened_on, notes | – | – | ✓ | ✓ |
| read internal notes | – | – | ✓ | ✓ |
| comment | own | – | ✓ | ✓ |
| delete tickets, manage users and categories, run the pipeline | – | – | – | ✓ |

Where it is decided:
- `api/permissions.py`: `can_view`, `can_comment` and `editable_fields`.
- `api/services/tickets.py`: `_visible_ticket` answers 404 both for a missing ticket and for one the caller may not see, so IDs cannot be probed.
- Route dependencies: `SignedIn`, `Agent` and `Admin` in `api/deps.py`.
- `api/v2/routers/tickets.py: detail()`: blanks `notes` for anyone below support agent.

**Signing in** (`api/services/auth.py: AuthService.login`):
1. `LoginLimiter.claim` counts the attempt before the password is checked: 5 failures in 15 minutes for one username from one network address give 429, and so do 50 for one username from all addresses together. A success takes its own address's failures back. Changing a password counts wrong current passwords the same way.
2. The password is checked against the PBKDF2-SHA256 hash (`security.verify_password`, 200,000 iterations).
3. Unknown usernames are checked against a dummy hash, so the response time does not reveal which names exist.
4. Accounts in `config/users.json` are copied into `users` on their first sign-in, but never in production. Any `APP_ENV` other than `dev` or `staging` counts as production.

**Tokens** (`security.create_access_token`, `current_user`):
- A JWT (HS256) carries `sub`, `role`, `iat` and `exp`.
- On every request, `current_user` reloads the account. A token is refused when the account is deactivated, or when it was issued before `users.tokens_valid_after`.
- `tokens_valid_after` moves on sign-out, password change, role change and deactivation, which ends every session of that account.
- The role always comes from the database, not from the token.

## 5. Ticket lifecycle

```mermaid
stateDiagram-v2
    [*] --> new: raised (app or feed)
    new --> in_progress: agent works on it
    in_progress --> pending: waiting for the requester or a third party
    pending --> in_progress
    new --> resolved
    in_progress --> resolved
    pending --> resolved
    resolved --> closed: confirmed
    resolved --> in_progress: reopened
    closed --> in_progress: reopened by an agent
    closed --> [*]
```

- **Statuses** (`schema.STATUSES`): `new` ("Open" in the UI), `in_progress`, `pending`, `resolved` and `closed`. A CHECK constraint enforces them.
- **Transitions**: the diagram shows the intended flow, but the code does not restrict transitions. A support agent may set any status, and each change is recorded.
- **Closed tickets**: a requester can no longer edit a closed ticket (`editable_fields`), and feeds cannot change it (business rule `closed_in_app`).
- **Priorities** (`schema.PRIORITIES`): `low`, `medium` (the default), `high` and `critical`.
- **IDs** (`api/repositories/tickets.py: next_ticket_id`):
  - Tickets raised in the app get `T-1000` and up.
  - The next number comes after the highest ID in `tickets` and in `ticket_activity`, so a deleted ticket's ID is never reused.
  - Feeds and v1 are limited to `T-000`…`T-999` by the contract pattern.
- **Every change is recorded** in `ticket_activity` by `TicketService.update` and `_changes`:
  - One row per field that really changed. Description and notes are logged as "changed", without the text.
  - `status_changed`, `priority_changed`, `assigned` and `unassigned` get their own actions.
  - `created`, `commented` (without the comment text) and `deleted` are recorded too.
- **Assignment** (`_assignable_user`): only to an active support agent or admin.
- **Deletion**:
  - Admins only.
  - Comments are deleted with the ticket (`ON DELETE CASCADE`).
  - History stays, because `ticket_activity.ticket_id` deliberately has no foreign key.

## 6. API request flow

Example: a support agent sets a ticket to resolved with `PATCH /api/v2/tickets/T-1003 {"status": "resolved"}`.

```mermaid
sequenceDiagram
    participant B as Browser (api.js)
    participant M as middleware.py
    participant R as routers/tickets.py
    participant D as deps.py / security.py
    participant S as services/tickets.py
    participant P as repositories
    participant DB as Database
    B->>M: PATCH + Bearer token
    M->>R: request ID assigned (observability.py), trace span and timer started
    R->>R: TicketPatch validates the body (unknown fields → 422)
    R->>D: SignedIn → current_user(token)
    D->>DB: load account, check active and tokens_valid_after
    R->>S: update(user, "T-1003", {"status": "resolved"})
    S->>DB: BEGIN
    S->>P: tickets.get → _visible_ticket (404 if hidden)
    S->>S: editable_fields → status allowed for clerk
    S->>P: update_ticket + activity.record("status_changed")
    S->>DB: COMMIT
    R-->>B: 200 TicketDetail (notes only for agents)
    M-->>B: X-Request-ID, security headers; one JSON log line, metrics updated
```

## 7. Database relationships

```mermaid
erDiagram
    customers ||--o{ tickets : "customer_id"
    users ||--o{ tickets : "reporter_id / assignee_id"
    categories |o--o{ tickets : "category_id"
    tickets ||--o{ ticket_comments : "ticket_id (cascade)"
    users ||--o{ ticket_comments : "author_id"
    users |o--o{ ticket_activity : "actor_id (null = system)"
    tickets ||..o{ ticket_activity : "ticket_id (no FK: history survives)"
    users |o--o{ pipeline_runs : "triggered_by"
    pipeline_runs ||--o{ pipeline_rejections : "run_id (cascade)"
```

`worklogs` (Module 8) is deliberately unlinked: its references are reconciled, not enforced.

How the database protects the data:
- CHECK rules guard status, priority, role, run status, source kind and rejection kind.
- Unique keys: `users.username`, `users.email`, `customers.name` and `categories.name`.
- Every change goes through Alembic: `migrations/versions/`, with `render_as_batch` for SQLite.

## 8. The data pipeline

### 8.1 Ingestion

Feeds arrive in three ways:
- **Files** dropped in `data/inbox/`. The course's `sources.ingest_files` lands each new file once, keyed by its SHA-256 in `state/files_manifest.json`.
- **REST API extracts**: `sources.ApiClient` pages through `GET /api/v1/tickets` and retries network errors, 5xx and 429 responses (honouring `Retry-After`) with exponential backoff. `fetch_incremental` asks only for records changed since the watermark in `state/tickets_api_watermark.json`. `app.pull` lands the result in `data/landing/tickets_api.csv`.
- **JSON files**: a list of ticket objects, or an API page with an `items` list.

`etl/runner.py: start_run(source, …)` runs any of these:
1. `stages.detect_kind` names the kind: `csv`, `json`, or `api` for a file in a `landing` folder.
2. `sources.file_checksum` fingerprints the content.
3. A `pipeline_runs` row is created.
4. If a succeeded run already loaded the same checksum, the run is recorded as `skipped` and stops. `force=True` processes it anyway.

### 8.2 Stages

```mermaid
flowchart TD
    A[start_run: checksum, run row] -->|same content loaded before| SK[status skipped]
    A --> X[extract: read_source → raw.csv]
    X --> C[clean: tidy_text, parse_number, parse_date]
    C --> D[find_duplicates: exact_repeat, older_version]
    D --> K[check_contract: TicketRow per row]
    K --> BR[business_rules: closed_in_app, estimate_too_large]
    BR --> Q[quality: metrics + gate + TicketTable]
    Q -->|failures| BL[status blocked, nothing loaded]
    Q --> L[load: apply_rows in one transaction<br>retry on OperationalError ×3]
    L --> RC[reconcile: compare with tickets table]
    RC -->|mismatch| F[status failed at reconcile]
    RC --> OK[status succeeded]
    X & C & D & K & BR & L -.->|exception| FL[status failed, failed_stage, error]
    FL -->|resume_run| X
```

**Extract** (`stages.read_source`):
- Every value is read as text, so the pipeline decides the types itself.
- The export-time column (`exported_at` or `updated_at`) is renamed to `exported_at`.
- `row_number` is added (1 = the first data row).
- The result is written to `data/stage/runs/run_<id>/raw.csv`.
- A missing required column raises `SourceError`, and the run fails in extract.

**Clean** (`stages.clean` → `app.clean`):
- Trims text and collapses spaces; lower-cases status.
- An empty ID becomes missing.
- `₹1,200.50` becomes 1200.5; both `YYYY-MM-DD` and `DD/MM/YYYY` dates are read.
- Unreadable values become missing, and the contract reports them.

**Duplicates** (`stages.find_duplicates`):
- Exact repeats are set aside first (the first copy stays).
- Then one row per ID is kept: the newest `exported_at`, and on a tie the later row (a stable sort on `exported_at`, then `row_number`).
- Each dropped row is recorded with the row that won.
- Rows without an ID are left for the contract.

**Contract** (`stages.check_contract` → `contract.validate_rows(df, keep=(row_number, exported_at))`):
- Each row goes through the Pydantic `TicketRow`.
- A failing row is set aside with every error; its rule code is `contract:<first field>`.

**Business rules** (`stages.business_rules`) run against the live database:
- `store.current_statuses` looks up the app status of each accepted ID.
- `closed_in_app` protects tickets that agents have closed.
- `estimate_too_large` keeps values within `Numeric(6, 1)`.

**Quality gate** (`stages.quality`):
- `dq.compute_metrics` measures row count, completeness, validity, uniqueness and freshness on the de-duplicated batch.
- `dq.quality_gate` compares them with `dq.THRESHOLDS` (strict) or `FEED_THRESHOLDS` (row count 1, freshness not gated).
- The Pandera `TicketTable` checks the accepted rows together.
- Any failure blocks the run.

**Rejected rows** (`store.replace_rejections`):
- Each rejected row is stored in `pipeline_rejections` with its kind, rule, reason, and the row exactly as it arrived (`stages.with_raw`).
- The run's rows are replaced, so a validate stage run again never doubles them.

**Load** (`store.apply_rows`, inside one `engine.begin()`):
1. `expected_rows` maps each customer name to the stored spelling, using `reconcile.normalise_name`, and rounds estimates to the column's precision.
2. `current_tickets` reads the existing rows; `differences` compares the four feed fields.
3. New IDs are inserted, changed rows updated and identical rows skipped. The writes use the course's `pipeline.upsert_parties` and `upsert_rows` (`INSERT … ON CONFLICT`).
4. Each insert or change is written to `ticket_activity` with `actor_id = NULL`. Inserts get `imported`; field changes get `updated` or `status_changed` with the old and new value.

**Reconcile** (`store.reconcile`):
- Reads the accepted IDs back and compares every field with what was expected.
- Any missing row or wrong value fails the run at reconcile, with the mismatches kept in `metrics.reconciliation`.

### 8.3 Idempotency

- **Same file**: a rerun is skipped by checksum (`store.last_success_with`) and the skip is recorded.
- **Same data, forced**: `apply_rows` writes only rows that differ, so the counts are 0 inserted and 0 updated. No history is written, and the table is identical (tested in `test_the_same_content_is_skipped_and_a_forced_rerun_changes_nothing`).
- **Overlapping feeds**: an upsert on `ticket_id` means a ticket is never inserted twice. The newest version within a feed wins; across feeds, the later run wins.
- **App-raised tickets** (`T-1000`+) cannot be matched by feed IDs (`^T-\d{3}$`).

### 8.4 Retry and recovery

Retries:
- `Run.load` retries `OperationalError` up to `LOAD_ATTEMPTS = 3` times, 0.5 s × attempt apart.
- Each attempt is a whole transaction, so nothing can be half-written or doubled.
- Each attempt first takes the load lock (`store.lock_loads`: `pg_advisory_xact_lock` on PostgreSQL, the write lock on SQLite), so two runs never compare against the same "before".
- The same transaction writes `completed_stages` and the counts, so a crash right after the commit leaves a run that resume finishes at reconcile without loading again.
- The attempts are counted in `pipeline_runs.load_attempts`.

Failures and resume:
- Any other exception marks the run `failed` with `failed_stage` and `error`. If the load failed, `failed` holds the number of accepted rows not loaded.
- `resume_run(run_id)` re-enters `Run.execute`, which skips every stage in `completed_stages` and reuses the staged files.
- Extract refuses to resume if the source's checksum has changed.
- `store.stale_runs(conn, older_than)` lists runs still `running` after `PIPELINE_STALE_MINUTES`; `store.summary` returns them as `stale_runs` and `views/pipeline.js` shows a warning that links to each. They are reported, never changed: a slow run may still be working.
- `fail_at` simulates a crash in any stage. For load, it fails inside the transaction, which proves the rollback.

### 8.5 Persistence of the run

Each step saves the run row (`Run.save` → `store.update_run`) in its own short transaction, so a failed load still
leaves an accurate run record. The one exception is the load's own result, which is saved inside the load transaction. The fields are listed in
[pipeline.md](pipeline.md#5-what-each-run-records).

## 9. Dashboard calculations

The dashboard makes two calls, `GET /dashboard` and `GET /dashboard/analytics` (`api/services/dashboard.py`), in
parallel, and repeats them every minute while the page is shown (`web/js/views/dashboard.js`).

**One vocabulary for numbers and lists** (`api/ticket_facts.py`):
- The ticket list's parameters (section 3 of api.md) describe every dashboard number.
- `fetch()` reads each visible ticket once with what its history says: latest and first move into resolved or closed,
  first comment by someone other than the reporter, last comment's author.
- `matches(fact, query)` decides every parameter. The dashboard counts with it, and the list uses it for the
  history-based parameters (`sla`, `waiting_on_me`, `resolved_*`, `backlog_on`, `first_response`, `resolved_in_app`);
  the others become SQL (`repositories/tickets.simple_conditions`). So a number and its list agree by construction.
- `merge(filters, extra)` combines the page's filters with a widget's own condition (statuses intersect, date ranges
  overlap); a contradiction gives value 0 and no link (`query: null`).
- `Counter` keeps the facts that pass the filters, and of those the ones created in the range.

**Period**: the range picks tickets by created day (server's local time zone). Arrows compare with the same number of
days just before; sparklines show the last 7 days; "all" has no earlier period, and its charts cover at most 731 days.
Requesters see their own tickets (`reporter_id = me`); viewers and up see every ticket.

**SLA** (`api/sla.py`, table `sla_targets`, editable on the Admin page): the clock runs from `created_at` while a ticket
is unresolved, pending included. Breached once the target has passed; at risk when under 20% is left; on track
otherwise. Resolved and closed tickets have no state.

| Figure | What it counts |
| --- | --- |
| Total, Open, In progress, Pending, Resolved, Closed | tickets created in the range, by current status ("Open" is `new`; "unresolved" is new, in progress or pending) |
| High priority, unresolved | priority high or critical, unresolved |
| Assigned to me / Waiting for an agent | unresolved, assigned to me (agents) / to nobody (others) |
| SLA breached / at risk / on track | unresolved tickets in the range, by SLA state |
| My work | assigned to me unresolved (requesters: my unresolved requests), overdue (breached), waiting on me; ignores the filters and range |
| Created vs resolved | per day (ranges up to 14 days) or week: created then; first resolved or closed in the app then (filters only) |
| Backlog trend | unresolved at the end of each day (weekly past 92 days): created by then, not resolved or closed by then |
| Workload by assignee | unresolved tickets in the range per assignee |
| First response time | time from creation to the first comment by anyone but the reporter, in buckets; median of those answered |
| Top 5 customers, Tickets by category | tickets in the range per customer / category |
| Unresolved tickets by age | days since `opened_on`: 0–2, 3–7, 8–30, over 30, plus "Opened date in the future" only when any exist |
| Resolved or closed; average and median time to resolve | as before: every resolved or closed ticket; times only for tickets resolved in the app |
| Recent activity | the latest 10 history rows in the range, with each ticket as it is now; the system's `seeded` data clean-ups stay in each ticket's history but are left out here, and the page folds one person's same-minute changes to a ticket into one row |
| Admin: users by role, workload, categories | `users_repo.count_by_role`, open tickets per agent, `categories_repo.tickets_by_category` |
| Pipeline: totals and rejections by rule | `SUM` over `pipeline_runs`, `GROUP BY kind, rule` over `pipeline_rejections` (`etl/store.summary`) |

Course tickets get `created_at` when they are loaded, and arrive already resolved or closed where they are, so they
have no resolution time. `uv run python -m app.seed --history` tops the database up to about 200 tickets over the last 90 days with
assignments, replies and resolutions (`app/sample_history.py`, once per database) so every chart has data.

## 10. Validation and error handling

**Requests** (`api/v2/schemas.py`):
- `RequestModel` strips whitespace and forbids unknown fields.
- Lengths, patterns and allowed values are declared on each field.
- `PatchModel` allows `null` only for clearable fields.
- Password rules apply on registration and password change.
- Any failure gives 422 with one entry per field.

**Errors** (`api/errors.py`):
- Every error has one shape: `{"error": {"code", "message", "details?"}}`.
- `AppError(status, message)` is raised by services; FastAPI's `HTTPException` and validation errors are converted to the same shape.
- An unexpected exception is logged with its request ID and answered with a generic 500 that names the ID.

**Data** is validated by:
- the course loaders and models (Modules 3–4);
- the contract (Module 10) in `app.ingest` and the pipeline;
- the database's CHECK, NOT NULL, unique and foreign-key rules.

**Pipeline errors** never escape a run: they become `failed` with the stage and message (section 8.4).

## 11. Testing strategy

The pytest suite is in `tests/`. Each test gets a fresh database with the 30 course tickets and the seed data
(`tests/conftest.py: engine`).

| Area | Tests |
| --- | --- |
| Course units (models, loaders, digest, logging) | `test_models.py`, `test_loaders.py`, `test_digest.py`, `test_logging.py` |
| Auth, tokens, limiter, roles | `test_api_auth.py`, `test_security_units.py` |
| Tickets, permissions, search, history | `test_api_tickets.py`, `test_api_comments_dashboard.py`, `test_api_admin.py` |
| v1 API, upserts, load, ingest | `test_v1_and_data_layer.py` |
| Migrations up and down, constraints | `test_migrations.py` |
| Pipeline stages, idempotency, retry, recovery, reconciliation, CLI | `test_etl.py` |
| Pipeline API, analytics against the database | `test_api_pipeline.py` |
| UI served with security headers | `test_web.py` |

Other checks:
- The same suite runs on PostgreSQL with `TEST_DATABASE_URL`.
- The course checkers (`checks/check_*.py`, `checks/review_v02.py`) run unmodified from the repository root.
- The UI was exercised with a scripted Edge browser (outside the repository; see [course/module-implementation-plan.md](course/module-implementation-plan.md#6-verification-evidence)).

## 12. Model scoring and the assistant (Modules 16–21)

### 12.1 Other clients of the API (Module 16)

`ui/streamlit_app.py` is a second client of API v1, built on `app.ui.client.ApiClient`: `login()` posts the form
to `/token` and keeps the token, `list_page()` sends `limit`, `offset` and `status`, and `friendly_error()` turns
`{"error": {...}}` into one sentence (403 becomes "Your role can't do this. Ask a clerk."). Streamlit reruns the
whole script on every click, so the token, user, offset and status filter live in `st.session_state`; changing
the filter resets the offset. Browser apps on other origins are allowed by `CORSMiddleware` in `create_app`,
from `get_settings()["cors_origins"]`.

### 12.2 Scoring a ticket's SLA risk (Modules 17–19)

```mermaid
flowchart LR
  H[data/history/tickets_history.csv] --> R[app.reasoning: label, time split, features, baselines]
  R --> T[app.ml.train: 4 candidates, MLflow runs, champion.joblib]
  T --> E[app.ml.evaluate: time folds, holdout, calibration, final.joblib]
  E --> S[app.ml.serve.score_frame]
  S --> B[batch: python -m app.ml.serve in.csv out.csv]
  S --> A[POST /api/v1/tickets/score]
  A --> W[web UI: MasterMind AI chat, Ask assistant and SLA risk]
```

- **Features**: `app.ml.features.add_features` is the only place features are made, for training and for
  serving: `hours_per_attachment` and `long_queue` on top of Module 17's six columns.
- **Champion**: `train.pick_champion` takes the best model by average precision that catches at least as many
  breaches as the rule (`is_urgent = 1`) on the validation rows; otherwise it keeps the rule.
- **Serving**: `api/scoring.py: score` validates the body (`ScoreIn`), loads the model once (`serve.load_model`,
  cached), and calls `score_frame`; a missing model is a 503, not a crash.
- **Data**: the model learns from the course's history file, not from the `tickets` table, which has no
  attachments, channel or breach label. No ticket is changed by scoring.

### 12.3 The assistant (Modules 20–21)

```mermaid
flowchart TD
  Q[POST /api/v1/assistant/ask, viewer+] --> I{guardrails.check_input}
  I -- empty, over 500 characters or injection --> X[400 Question refused + trace]
  I -- allowed --> P[redact_pii: CARD, PHONE, EMAIL, PAN]
  P --> V[tracing.load_prompt: prompts/agent_v1.txt, version and hash]
  V --> L[agent.run: at most 4 steps]
  L -->|each step| G[Gateway.complete: route, cache, budget, cost]
  G -->|tool request| TB[Toolbox.run: Pydantic args, read-only]
  TB --> DB[(tickets via the v1 store)]
  TB --> HB[handbook: hybrid BM25 + vector search]
  L --> O[check_output: secrets, system prompt, personal data]
  O --> TR[tracing.record: one redacted JSON line]
  TR --> OUT[200 answer, sources, tools, model, trace_id]
  G -- budget spent --> Z[429]
```

The Module 21 code follows the course kit (`src/app/llm/agent.py`, `tools.py`, `guardrails.py`, `gateway.py`,
`tracing.py`, `src/app/api/assistant.py`), with this project's additions noted below.

- **Handbook answers (Module 20)**: `chunking.build_chunks` cuts `data/handbook/*.md` into windows of at most
  80 words with a 15-word overlap and the title in front; `search.Retriever` fuses BM25 and vector rankings with
  reciprocal rank fusion, 1/(60 + rank); `rag.ask` builds the prompt from numbered extracts, validates the JSON
  answer with Pydantic, retries once, then falls back. `evals.run_evals` scores the golden set.
- **Tools**: `tools.Toolbox(store, retriever)` has `count_by_status`, `get_record` and `search_handbook`.
  Arguments are checked with Pydantic models; an unknown tool or a bad argument comes back as `{"error": ...}`.
  This project's tools know version 2's statuses (`pending`, `closed`) and 4-digit IDs (`T-1000` and up).
  `mcp_server.py` serves the same tools over MCP (stdio).
- **Agent**: `agent.run(question, tools, llm)` sends the prompt from `prompts/agent_<PROMPT_VERSION>.txt` and a
  transcript. A `{"tool"}` reply runs a tool and appends its result as data; an `{"answer"}` reply ends the loop;
  anything else, or 4 steps, ends with `GIVE_UP`. Added here: the answer keeps only sources the handbook search
  really returned in that run, so a model cannot cite pages that do not exist.
- **Guardrails**: `check_input` refuses empty, over-long and injection-like questions (the kit's patterns plus
  "ignore your rules" and "pretend you are the developer"); `redact_pii` hides cards, phones, emails and PANs
  before the model and the trace; `check_output` refuses secret patterns, the real `JWT_SECRET` value and lines
  of the system prompt, and redacts personal data.
- **Gateway**: `gateway.Gateway.complete` routes long or comparative questions to the strong model, keys its cache
  on the model, system prompt and transcript (so changed ticket data is never served stale), and records every
  call's cost `(input x price_in + output x price_out) / 1,000,000`. Past `LLM_DAILY_BUDGET` it raises
  `BudgetExceeded`. Added here: the budget starts again each UTC day, the cache keeps the newest 512 answers, a
  lock keeps parallel requests from racing, and `usage()` feeds `GET /api/v1/assistant/usage` (admins).
- **Traces**: `tracing.record` appends one JSON line per question to `LLM_TRACE_FILE` (redacted question,
  prompt version and hash, tools, calls, cost, latency, output check), refusals and over-budget requests included.
- **Provider**: `LLM_PROVIDER=offline` uses `agent.OfflineAgentLLM`, a deterministic stand-in that is not a
  language model; `anthropic` or `openai` use the real clients in `client.py`.
- **Who may ask**: viewers and above, the same as v1 reads; the tools never write.
