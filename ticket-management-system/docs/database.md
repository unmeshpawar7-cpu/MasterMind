# Database design

The schema is defined once, in [../src/app/schema.py](../src/app/schema.py) (SQLAlchemy Core), and real
databases are moved to it by the Alembic migrations in [../migrations/versions/](../migrations/versions/).
`alembic check` confirms the two agree. It runs on SQLite (development, `db/dev.db`) and PostgreSQL
(production); both are tested.

## 1. Entity-relationship diagram

```mermaid
erDiagram
    customers ||--o{ tickets : "raises"
    categories |o--o{ tickets : "classifies"
    users |o--o{ tickets : "reports (reporter_id)"
    users |o--o{ tickets : "works on (assignee_id)"
    tickets ||--o{ ticket_comments : "has (cascade delete)"
    users ||--o{ ticket_comments : "writes"
    users |o--o{ ticket_activity : "acts (actor_id)"
    tickets ||..o{ ticket_activity : "history (ticket_id, no FK)"
    tickets ||..o{ worklogs : "reconciled with (ticket_ref, no FK)"

    customers { int customer_id PK
                string name UK
                string priority }
    tickets { string ticket_id PK
              int customer_id FK
              numeric estimate_hours
              date opened_on
              string status
              text notes
              string title
              text description
              string priority
              int category_id FK
              int reporter_id FK
              int assignee_id FK
              datetime created_at
              datetime updated_at }
    users { int user_id PK
            string username UK
            string email UK
            string full_name
            string role
            string password_hash
            bool is_active
            datetime tokens_valid_after
            datetime created_at
            datetime updated_at }
    categories { int category_id PK
                 string name UK
                 string description
                 bool is_active
                 datetime created_at }
    ticket_comments { int comment_id PK
                      string ticket_id FK
                      int author_id FK
                      text body
                      datetime created_at }
    ticket_activity { int activity_id PK
                      string ticket_id
                      int actor_id FK
                      string action
                      string field
                      text old_value
                      text new_value
                      datetime created_at }
    worklogs { string worklog_id PK
               string ticket_ref
               string customer_name
               numeric hours_logged
               date logged_on }
    users |o--o{ pipeline_runs : "triggered_by"
    pipeline_runs ||--o{ pipeline_rejections : "run_id (cascade)"
    pipeline_runs { int run_id PK
                    string source_kind
                    string source_name
                    string source_checksum
                    string status
                    json completed_stages
                    json metrics
                    json log
                    int triggered_by FK }
    pipeline_rejections { int rejection_id PK
                          int run_id FK
                          int row_number
                          string ticket_id
                          string kind
                          string rule
                          json record }
```

Solid lines are foreign keys. Dotted lines are relationships that deliberately have **no** foreign key:
the activity log must outlive deleted tickets, and work logs come from outside and may be wrong
(finding the wrong ones is the point of Module 8's reconciliation).

## 2. Tables

All names of keys and rules follow one naming convention (`pk_<table>`, `fk_<table>_<column>`,
`uq_<table>_<column>`, `ck_<table>_<rule>`, `ix_...`), so every database and migration agrees (Module 7).

### customers (Module 7)

| Column | Type | Rules |
| --- | --- | --- |
| customer_id | INTEGER | primary key |
| name | VARCHAR(100) | NOT NULL, UNIQUE |
| priority | VARCHAR(20) | NULL: the priority this customer's new tickets start at (Module 29's expand step; not used yet) |

A customer name is stored once; tickets point at it (normalisation). New names are added inside the
same transaction as the ticket that introduces them.

### tickets (Modules 7, 8, ticket management)

| Column | Type | Rules | Added by |
| --- | --- | --- | --- |
| ticket_id | VARCHAR(20) | primary key | 996a0220d907 |
| customer_id | INTEGER | NOT NULL, FK → customers | 996a0220d907 |
| estimate_hours | NUMERIC(6,1) | NOT NULL, CHECK ≥ 0 | 996a0220d907 |
| opened_on | DATE | NOT NULL | 996a0220d907 |
| status | VARCHAR(20) | NOT NULL, CHECK in `new, in_progress, pending, resolved, closed` | 996a0220d907, widened by 32459e2c7dac |
| notes | TEXT | optional (internal notes) | c909acecaa7e |
| title | VARCHAR(200) | optional (imported tickets have none) | 32459e2c7dac |
| description | TEXT | optional | 32459e2c7dac |
| priority | VARCHAR(20) | NOT NULL, default `medium`, CHECK in `low, medium, high, critical` | 32459e2c7dac |
| category_id | INTEGER | optional, FK → categories | 32459e2c7dac |
| reporter_id | INTEGER | optional, FK → users (null for imported tickets) | 32459e2c7dac |
| assignee_id | INTEGER | optional, FK → users | 32459e2c7dac |
| created_at | TIMESTAMP WITH TIME ZONE | NOT NULL, default now | 32459e2c7dac |
| updated_at | TIMESTAMP WITH TIME ZONE | NOT NULL, default now, set on every update made through SQLAlchemy Core | 32459e2c7dac |

**Ticket IDs.** The helpdesk source and API v1 use `T-000` to `T-999` (the data contract's pattern
`^T-\d{3}$`). Tickets created in v2 are numbered from `T-1000` upwards, so the two ranges never
collide. A number is never reused, even after a delete, because the activity log still holds its history.

### users (ticket management, Module 15)

| Column | Type | Rules |
| --- | --- | --- |
| user_id | INTEGER | primary key |
| username | VARCHAR(30) | NOT NULL, UNIQUE (the API also limits it to `^[a-z0-9][a-z0-9_.-]{2,29}$`) |
| email | VARCHAR(254) | optional, UNIQUE |
| full_name | VARCHAR(100) | NOT NULL |
| role | VARCHAR(20) | NOT NULL, default `user`, CHECK in `user, viewer, clerk, admin` |
| password_hash | VARCHAR(200) | NOT NULL; `pbkdf2_sha256$200000$<salt>$<hash>`, never the password |
| is_active | BOOLEAN | NOT NULL, default true; users are deactivated, never deleted |
| tokens_valid_after | TIMESTAMP WITH TIME ZONE | optional; tokens issued before it are refused (logout, password change, role change) |
| created_at, updated_at | TIMESTAMP WITH TIME ZONE | NOT NULL, default now |

### categories (ticket management)

| Column | Type | Rules |
| --- | --- | --- |
| category_id | INTEGER | primary key |
| name | VARCHAR(50) | NOT NULL, UNIQUE (case-insensitive uniqueness is also checked by the service) |
| description | VARCHAR(200) | optional |
| is_active | BOOLEAN | NOT NULL, default true; inactive categories cannot be chosen for tickets |
| created_at | TIMESTAMP WITH TIME ZONE | NOT NULL, default now |

A category in use cannot be deleted (the foreign key would refuse it, and the API answers 409); it can be deactivated.

### ticket_comments (ticket management)

| Column | Type | Rules |
| --- | --- | --- |
| comment_id | INTEGER | primary key |
| ticket_id | VARCHAR(20) | NOT NULL, FK → tickets **ON DELETE CASCADE** |
| author_id | INTEGER | NOT NULL, FK → users |
| body | TEXT | NOT NULL, CHECK `length(body) > 0` (the API also limits it to 5,000 characters) |
| created_at | TIMESTAMP WITH TIME ZONE | NOT NULL, default now |

### ticket_activity (ticket management: the audit trail)

| Column | Type | Rules |
| --- | --- | --- |
| activity_id | INTEGER | primary key |
| ticket_id | VARCHAR(20) | NOT NULL; **no foreign key**, so history survives a delete |
| actor_id | INTEGER | optional, FK → users (null for the seed script and the ticket pipeline) |
| action | VARCHAR(30) | NOT NULL: `created`, `updated`, `status_changed`, `priority_changed`, `assigned`, `unassigned`, `commented` (without the text), `deleted`, `seeded`, `imported` (added by a pipeline run) |
| field | VARCHAR(30) | the changed field, for change actions |
| old_value, new_value | TEXT | readable values, cut to 200 characters; text fields (description, notes) are logged without copying their content |
| created_at | TIMESTAMP WITH TIME ZONE | NOT NULL, default now |

The history of assignments is kept here (`assigned` / `unassigned` entries), so there is no separate
assignments table; the current assignee is `tickets.assignee_id`.

### pipeline_runs (ticket pipeline: one row per run)

| Column | Type | Rules |
| --- | --- | --- |
| run_id | INTEGER | primary key |
| source_kind | VARCHAR(10) | NOT NULL; CHECK in (`csv`, `json`, `api`) |
| source_name | VARCHAR(255) | NOT NULL; the path that was run |
| source_checksum | VARCHAR(64) | NOT NULL; SHA-256 of the file, used to skip content already loaded |
| status | VARCHAR(20) | NOT NULL, default `running`; CHECK in (`running`, `succeeded`, `failed`, `blocked`, `skipped`) |
| strict | BOOLEAN | NOT NULL, default false; whether the full contract thresholds applied |
| completed_stages | JSON | NOT NULL; the checkpoint: stages finished so far |
| failed_stage, error | VARCHAR(20), TEXT | where and why the run stopped |
| load_attempts | INTEGER | NOT NULL, default 0 |
| records_read, duplicates, rejected, accepted, inserted, updated, unchanged, failed | INTEGER | NOT NULL, default 0 |
| metrics | JSON | quality metrics, gate failures, reconciliation result |
| log | JSON | NOT NULL; `{at, stage, message}` entries |
| triggered_by | INTEGER | optional, FK → users (null for the command line) |
| started_at, finished_at | TIMESTAMP WITH TIME ZONE | `started_at` NOT NULL, default now |

### pipeline_rejections (ticket pipeline: every row set aside)

| Column | Type | Rules |
| --- | --- | --- |
| rejection_id | INTEGER | primary key |
| run_id | INTEGER | NOT NULL, FK → pipeline_runs **ON DELETE CASCADE** |
| row_number | INTEGER | NOT NULL; 1 = the source's first data row |
| ticket_id | VARCHAR(20) | the ID as read, if any (no foreign key: the row was not loaded) |
| kind | VARCHAR(20) | NOT NULL; CHECK in (`duplicate`, `contract`, `business_rule`) |
| rule | VARCHAR(40) | NOT NULL; e.g. `exact_repeat`, `contract:status`, `closed_in_app` ([data-contracts.md](data-contracts.md)) |
| reason | TEXT | NOT NULL; readable explanation |
| record | JSON | NOT NULL; the row exactly as received |

### worklogs (Module 8)

| Column | Type | Rules |
| --- | --- | --- |
| worklog_id | VARCHAR(20) | primary key |
| ticket_ref | VARCHAR(30) | NOT NULL; no foreign key on purpose (references can be messy) |
| customer_name | VARCHAR(100) | NOT NULL |
| hours_logged | NUMERIC(6,1) | NOT NULL |
| logged_on | DATE | NOT NULL |

## 3. Indexes

| Index | Columns | Serves |
| --- | --- | --- |
| ix_tickets_status_opened_on | tickets(status, opened_on) | status lists in date order; the query plan in `app.plan` uses it (Module 7) |
| ix_tickets_assignee_id | tickets(assignee_id) | "assigned to me", workload per agent |
| ix_tickets_reporter_id | tickets(reporter_id) | a requester's own tickets and dashboard |
| ix_tickets_priority | tickets(priority) | priority filter and high-priority counts |
| ix_tickets_category_id | tickets(category_id) | category filter, tickets per category |
| ix_ticket_comments_ticket_id_created_at | ticket_comments(ticket_id, created_at) | a ticket's conversation in order |
| ix_ticket_activity_ticket_id | ticket_activity(ticket_id) | a ticket's history |
| ix_ticket_activity_created_at | ticket_activity(created_at) | the newest activity first |
| ix_worklogs_ticket_ref | worklogs(ticket_ref) | reconciliation joins (Module 8) |
| ix_pipeline_runs_started_at | pipeline_runs(started_at) | run history, newest first |
| ix_pipeline_runs_source_checksum | pipeline_runs(source_checksum) | "already loaded?" on every run and source listing |
| ix_pipeline_rejections_run_id_row_number | pipeline_rejections(run_id, row_number) | a run's rejected rows in source order |
| ix_pipeline_rejections_rule | pipeline_rejections(rule) | rejections by rule (error summary) |

Primary keys and UNIQUE rules (`username`, `email`, `customers.name`, `categories.name`) are indexed by the database itself.

## 4. Migrations

| # | Revision | Change | Module |
| --- | --- | --- | --- |
| 1 | 996a0220d907 | create customers and tickets | 7 |
| 2 | c909acecaa7e | add tickets.notes and ix_tickets_status_opened_on | 7 |
| 3 | ffc8c4aba1f0 | add worklogs | 8 |
| 4 | c66c1184606f | add users and categories | ticket management |
| 5 | 32459e2c7dac | add ticket management columns, five statuses, priorities, their indexes | ticket management |
| 6 | 929260df3cf2 | add ticket_comments and ticket_activity | ticket management |
| 7 | 2f1116692cbf | add pipeline_runs and pipeline_rejections | ticket pipeline |
| 8 | a7d3c5e91b42 | add sla_targets with the default hours per priority | dashboard |
| 9 | b428731d9aa1 | add assistant_actions, the audit trail of changes confirmed in the chat | MasterMind AI |
| 10 | m29a0priority | add customers.priority, nullable (an expand step: backfill and NOT NULL come later) | 29 |

Every change is **backward compatible** (Module 7's expand step): new columns are optional or filled by a
server default, so Module 7's loader, Module 12's pipeline and API v1 keep working unchanged.

Migration 5 is partly written by hand, because autogenerate cannot see CHECK rules. On SQLite it
rebuilds the table in batch mode (`recreate="always"`); on PostgreSQL it alters the table in place, so
`alembic upgrade head --sql` can print the SQL for review. SQLite cannot add a column with a
`CURRENT_TIMESTAMP` default, or change a CHECK rule, in place. Its downgrade first folds the new statuses
into the nearest old ones (`pending` → `in_progress`, `closed` → `resolved`), then restores the
three-status rule.

Commands:

```bash
uv run alembic upgrade head        # build or update the database
uv run alembic check               # schema.py and the migrations agree
uv run alembic downgrade -1        # undo the newest migration
uv run alembic history             # list them
```

## 5. Data loading and seed data

| Command | What it does |
| --- | --- |
| `uv run python -m app.load` | Replaces customers and tickets with the 30 reference tickets in `data/tickets_db.csv` (Module 7), clearing comments and history too. It refuses while the database holds anything made in the app: other tickets, comments or recorded changes; `--force` resets anyway. |
| `uv run python -m app.load --if-empty` | The same load, but only into a database that was never used. On any other database it changes nothing and exits 0, so the container stacks can run it at every start. |
| `uv run python -m app.seed` | Creates the bootstrap accounts from `config/users.json`, the six default categories, and **demo data**: titles, descriptions, priorities, categories and assignees for tickets that have no title yet, plus a few comments. Safe to run again; it never overwrites a ticket that already has a title. With `APP_ENV=prod` it creates only the categories, because the training passwords are public. |
| `uv run python -m app.seed --admin <username>` | Creates one admin account and asks for its password (or reads `ADMIN_PASSWORD` or `ADMIN_PASSWORD_FILE`). This is the way into a new production database. |
| `uv run python -m app.seed --no-demo` | Accounts and categories only. |
| `uv run python -m app.etl run <file>` | The ticket pipeline: validates a feed and upserts the accepted rows into tickets, with history entries and a run record. Owns the same four fields. See [pipeline.md](pipeline.md). |
| `uv run python -m app.pipeline backfill --start 2026-12-14 --end 2026-12-16` | Module 12's pipeline: upserts landed changes into tickets. It owns only `customer_id`, `estimate_hours`, `opened_on` and `status`, so ticket-management fields survive every rerun. |

## 6. Transactions and integrity

- Every write in the services runs in **one transaction** (`engine.begin()`): a ticket change and its
  activity entries, a new ticket and its new customer, a comment and its activity entry are saved
  together or not at all.
- Every query is built with SQLAlchemy Core, so values are bound parameters (no SQL injection).
  Search text is matched with `LIKE` after escaping `%`, `_` and `\`.
- SQLite enforces foreign keys only when asked; `app.database.get_engine` turns them on for every connection.
- Times are stored in UTC. SQLite returns them without a time zone, and the API adds UTC before sending them.
