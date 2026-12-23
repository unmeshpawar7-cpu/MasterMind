# Project gap analysis

A comparison of the Zero to Production course (Modules 3 to 15, ticket variant) with this repository, the gaps
found on 18 December 2026, and how each was closed. How the result works is in [../logic.md](../logic.md).

**Reference used.** The course kits from the reference repository (https://github.com/surendrapanpaliya/zero_to_production),
ticket app only, were kept in `zero_to_production-main/` until commit `2f9c6d5` and are still in the Git history. Module 3's kit (`models.py`, `sample_data.py`, `checks/check_models.py`) came from the
same download. Each module's README and its solution code were compared with this project. The checkers ship with
the kits, and they were run unmodified.

## 1. Module requirements and where they are met

| Module | Course requirement (from the kit README and checker) | Implementation | Checker | Status |
| --- | --- | --- | --- | --- |
| 3 Values, control flow | a `Ticket` record, parsing and validation of raw rows | `models.py`, `sample_data.py` | check_models 5/5 | met |
| 4 Functions, files | CSV and JSON loaders, a CLI, a report file | `loaders.py`, `cli.py` | check_loaders 7/7 | met |
| 5 Testing | pytest suite with fixtures, debugging, logging; Gate 1 | `tests/`, `digest.py` | check_tests 7/7; check_gate1 5/7 | met (Gate 1's two open lines need a `gate1-<name>` branch and no uncommitted changes) |
| 6 SQL | retrieval, aggregation, window queries | `db.py`, `query.py`, `sql/q1…q7` | check_sql 7/7 | met |
| 7 Data modelling | schema with keys and CHECK rules, load, query plans, Alembic migrations | `schema.py`, `database.py`, `load.py`, `plan.py`, `migrations/` | check_schema 7/7, check_migrations 7/7 | met |
| 8 Joins, reconciliation | second source, exception report | `load_sources.py`, `reconcile.py`, `sql/recon/` | check_recon 7/7 | met |
| 9 Transformation | cleaning with reasons, pandas and Polars transforms | `clean.py`, `transform.py` | check_clean 7/7, check_transform 7/7 | met |
| 10 Contracts, quality | written contract, Pydantic row rules, Pandera table rules, metrics, quality gate, quarantine | `contracts/tickets.md`, `contract.py`, `dq.py`, `ingest.py` | check_contract 7/7 | met |
| 11 Ingestion | inbox files loaded once (checksums), API pull with retries, paging and watermark | `sources.py`, `pull.py` | check_ingest 7/7 | met |
| 12 Rerunnable pipelines | idempotent upsert, checkpoints, resume after a crash, backfill | `pipeline.py` | check_pipeline 7/7 | met |
| 13 Gate 2 | review of reruns, recovery, hygiene | the whole data layer | review_v02 10/10 | met |
| 14 HTTP API | versioned REST API, validation, error format, OpenAPI | `api/v1.py`, `api/main.py`, `api/errors.py` | check_api 7/7 | met |
| 15 Persistence, access | database-backed API, hashed passwords, JWT, roles, OWASP review | `api/security.py`, `api/repository.py`, `api/permissions.py` | check_access 7/7 | met |
| 16 UI integration | API client with friendly errors, Streamlit screens, CORS | `ui/client.py`, `ui/streamlit_app.py`, `api/main.py` | check_ui 7/7 | met |
| 17 Data reasoning | label, time split, leak-free features, baselines, problem card | `reasoning.py`, `docs/problem-card.md` | check_reasoning 7/7 | met |
| 18 Predictive blueprint | features, pipeline, leaderboard, MLflow, champion | `ml/` | check_model 7/7 | met |
| 19 Evaluation, deployment | time folds, holdout, calibration, batch and API scoring | `ml/evaluate.py`, `ml/serve.py`, `api/scoring.py` | check_eval 7/7 (scratch database) | met |
| 20 LLM blueprint | chunks, hybrid search, validated JSON answer, evals | `llm/` | check_llm 7/7 | met |
| 21 LLM deployment | tools, agent, MCP, guardrails, gateway, traces, live endpoint | `llm/`, `api/assistant.py` | check_assistant 7/7, checkpoint 8/8 (no course kit: written here) | met with the offline stand-in |

Checker scores are from the final run recorded in
[module-implementation-plan.md](module-implementation-plan.md#6-verification-evidence).

## 2. Gaps found

The course teaches each data step as its own exercise. In the first version of this project they stayed that way:
they passed their checkers, but the ticket system did not use them together.

| # | Gap | Effect before |
| --- | --- | --- |
| G1 | The Module 12 pipeline loaded API rows straight into `tickets` without the Module 9 cleaning or the Module 10 contract | bad feed rows could reach the tickets agents work on |
| G2 | Rejected rows went only to CSV files (`reports/rejected.csv`, `data/quarantine/`) | no history of what was rejected, when, or why, and nothing the app could show |
| G3 | Run state lived in JSON files under `state/runs/`, one per day | no run ID, source, counts of inserted, updated or duplicate rows, or durations |
| G4 | Duplicate rows were dropped without a record of which rows or why | duplicates could not be explained |
| G5 | No reconciliation after a load | a load that wrote something unexpected would go unnoticed |
| G6 | Only the CSV landing file could be loaded into the app; JSON and inbox files stopped at landing or validation | three course sources never reached the ticket system |
| G7 | Pipeline changes did not appear in a ticket's history | agents could not see that a feed changed a ticket |
| G8 | A feed could overwrite a ticket an agent had closed | agents' work could be undone by a feed |
| G9 | No pipeline monitoring, data-quality view or error summary in the UI | admins had to read files on the server |
| G10 | The dashboard had counts but no trends | no created/resolved trend, backlog age or time to resolve |
| G11 | Code review findings (see section 4) | security and data-loss defects |

## 3. How each gap was closed

| Gap | Change | Where | Tests |
| --- | --- | --- | --- |
| G1, G6 | Integrated pipeline: extract, clean, duplicates, contract, business rules, quality gate, load, reconcile; CSV, JSON and API extracts | `etl/stages.py`, `etl/runner.py` | `test_etl.py` |
| G2 | `pipeline_rejections` table: row number, ticket, kind, rule, reason, the row as received | `schema.py`, migration `2f1116692cbf`, `etl/store.py` | `test_rejected_rows_keep_their_reason_and_the_row_as_received` |
| G3 | `pipeline_runs` table: run ID, source and checksum, who started it, timestamps, status, stages, all counts, metrics, log | same | every `test_etl.py` test asserts the run record |
| G4 | Duplicates set aside with the row that won (`exact_repeat`, `older_version`) | `stages.find_duplicates` | `test_json_and_api_extracts_are_read_and_the_newest_version_wins` |
| G5 | Reconcile stage compares every accepted row with the table | `store.reconcile` | `test_reconciliation_fails_the_run_when_the_table_disagrees` |
| G7 | `imported`, `updated` and `status_changed` history entries, actor "System" | `store.apply_rows` | `test_a_feed_inserts_updates_and_writes_the_history` |
| G8 | Business rule `closed_in_app` | `stages.business_rules` | `test_tickets_closed_in_the_app_are_not_changed_by_the_feed` |
| G9 | `/api/v2/pipeline` (summary, sources, runs, rejections, start, resume) and the Pipeline screens | `api/v2/routers/pipeline.py`, `api/services/pipeline.py`, `web/js/views/pipeline.js` | `test_api_pipeline.py` |
| G10 | `/api/v2/dashboard/analytics` and the Ticket analytics card | `api/services/dashboard.py`, `web/js/views/dashboard.js` | `test_analytics_match_the_database` |

Idempotent reruns:
- Content already loaded (same checksum) is skipped.
- A forced rerun writes only the rows that changed.

Retries and recovery:
- A load is retried up to 3 times on transient database errors.
- A failed run resumes from its last completed stage, reusing the staged files.

All of these are tested in `test_etl.py`.

The course modules themselves were not rewritten:
- `app.pipeline` and `app.ingest` keep working as their checkers expect.
- The new pipeline reuses their functions: `clean.tidy_text`, `parse_number`, `parse_date`; `contract.validate_rows` (given an optional `keep` argument that leaves its default behaviour unchanged); `dq.compute_metrics` and `quality_gate`; `pipeline.upsert_parties` and `upsert_rows`; `sources.file_checksum`; `reconcile.normalise_name`.

## 4. Review findings fixed

A code review on 18 December 2026 found nine defects. All were fixed and covered by tests before the pipeline work:

| Finding | Fix |
| --- | --- |
| A bootstrap account (e.g. `admin`/`admin-pass-1`) could sign in on a deployment where the seed never ran | first-login copy from `config/users.json` only when `APP_ENV` is not `prod` |
| Requesters could read agents' internal notes | `notes` blanked below support agent |
| Parallel wrong passwords could all slip past the login limit | the attempt is counted before the password is checked (`LoginLimiter.claim`) |
| The login limiter kept every username ever tried | names without recent failures are dropped |
| Comment text was copied into the history and outlived a deleted ticket | `commented` entries no longer hold the text |
| The skip link sent keyboard users to the dashboard | it moves focus without changing the route |
| `app.ingest` lost rows without an ID before quarantining them | every such row is quarantined |
| `app.load` silently deleted tickets raised in the app and left stale history | refuses when app data exists unless `--force`, and clears history with the tickets |
| A migration could not produce offline SQL and copied the table on PostgreSQL | table rebuild only on SQLite |

## 5. Decisions and remaining limits

- **Feed thresholds**: the contract's 25-row minimum and 24-hour freshness are for the daily batch. Small incremental feeds are gated on completeness, validity and uniqueness only unless `--strict` is used. See [../data-contracts.md](../data-contracts.md#6-table-rules-and-the-quality-gate-appcontracttickettable-with-pandera-appdq-module-10).
- **Future dates**: no "opened after export" rule was added. The contract window allows `opened_on` up to 2028, and the course data uses dates in 2027.
- **Runs are synchronous**: a run started from the UI finishes within the request. This suits the course data, which is at most a few hundred rows; larger feeds should run from the command line or a scheduler.
- **Loads take turns**: two runs can start at once, but each load takes a lock first, so the second compares against the first one's result and nothing is inserted or logged twice (`test_two_runs_at_once_load_one_after_the_other`). On SQLite the wait is limited by the 5 s busy timeout.
- **A run killed mid-way** stays `running` until someone resumes it.
- **Feed order across files**: no per-ticket source time is stored, so an older file run after a newer one sets the older values again. The history shows each change. Run files oldest first, as the course's backfill does.
- **Not verified**: three or more runs at once, several server processes, feeds over 100,000 rows (100,000 rows took about 3 s on SQLite, peaking at about 195 MB of memory), browsers other than Edge, and screen readers.
