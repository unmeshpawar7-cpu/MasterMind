# MasterMind

Team MasterMind's project for the *Zero to Production* programme: a **support ticket management system**
built by following Modules 3 to 30, from Python basics and SQL to a containerised, monitored service with a
predictive model and an LLM assistant.

| Folder | What is in it |
| --- | --- |
| [ticket-management-system/](ticket-management-system/) | The application: support portal, web app, REST API, data pipeline, Streamlit UI, SLA-risk model, assistant and MasterMind AI chat |
| [ai_training/](ai_training/) | Scripts and weights that build the optional `ticketbot-english` chat model for Ollama |
| [presentation/](presentation/) | The competition deck (PowerPoint) |

## Start here

```bash
cd ticket-management-system
uv sync
uv run alembic upgrade head && uv run python -m app.load && uv run python -m app.seed   # database + demo data
uv run uvicorn app.api.main:app --port 8000                   # then open http://127.0.0.1:8000/
```

The seed creates training accounts for a local demo, such as `admin` / `admin-pass-1`; the full list is in
[ticket-management-system/README.md](ticket-management-system/README.md#development-accounts). Never run the
seed on a shared or production database.

## Application links

With the server running on your computer:

| Link | What it is | Who can use it |
| --- | --- | --- |
| <http://127.0.0.1:8000/> | Support portal: search, services, Create New Ticket (plain HTML, no JavaScript) | Everyone |
| <http://127.0.0.1:8000/help> | Help & Support: searchable answers, resolution targets, contact | Everyone |
| <http://127.0.0.1:8000/app/#/login> | Sign in to the web app | Everyone with an account |
| <http://127.0.0.1:8000/app/#/dashboard> | Dashboard: KPIs, SLA badges, charts, My work, recent activity | Signed in |
| <http://127.0.0.1:8000/app/#/tickets> | Ticket list with search, filters and paging | Signed in (requesters see their own) |
| <http://127.0.0.1:8000/app/#/tickets/new> | Raise a ticket | Signed in |
| <http://127.0.0.1:8000/app/#/admin> | Admin dashboard, categories, SLA targets | Admin |
| <http://127.0.0.1:8000/app/#/admin/users> | User management | Admin |
| <http://127.0.0.1:8000/app/#/admin/pipeline> | Data pipeline runs, rejected rows, data quality | Admin |
| <http://127.0.0.1:8000/docs> | Swagger: try every API call (Authorize first) | Developers (hidden when `APP_ENV=prod`) |
| <http://127.0.0.1:8000/redoc> | The same API reference, easier to read | Developers (hidden when `APP_ENV=prod`) |
| <http://127.0.0.1:8000/health> and [/health/ready](http://127.0.0.1:8000/health/ready) | Liveness and database readiness | Monitoring |
| <http://127.0.0.1:8000/metrics> | Request counts and durations by route | Monitoring |
| <http://127.0.0.1:8501> | Streamlit UI (start it with `uv run streamlit run ui/streamlit_app.py`) | Signed in |

The **MasterMind AI** chat opens from the ticket mascot at the bottom right of any signed-in page.

## From zero to production

The programme takes one idea, a ticket desk, through every stage a real service goes through. Each stage below
is a set of modules, and each left something you can open or run in this repository.

| Stage | Modules | What we built | See it |
| --- | --- | --- | --- |
| **1. Write code that works** | 3-5 | Ticket models, file loaders that log bad rows, a daily digest, and a test suite that catches planted bugs | `uv run pytest`; `checks/check_tests.py` |
| **2. Store data properly** | 6-8 | SQL questions, a schema with keys and indexes, Alembic migrations, joins that reconcile work logs with tickets | [ticket-management-system/docs/database.md](ticket-management-system/docs/database.md); `uv run alembic upgrade head` |
| **3. Trust the data** | 9-10 | Cleaning messy exports, a written data contract, quarantine for rejected rows, a quality gate | [ticket-management-system/docs/data-contracts.md](ticket-management-system/docs/data-contracts.md) |
| **4. Move data reliably** | 11-13 | Ingestion from files and an API, a pipeline that is safe to rerun and resumes after a crash, run history | **Pipeline** page; [ticket-management-system/docs/pipeline.md](ticket-management-system/docs/pipeline.md) |
| **5. Serve it over the web** | 14-15 | A REST API with sign-in, four roles checked on every request, and persistence behind services and repositories | **Swagger** at `/docs`; [ticket-management-system/docs/api.md](ticket-management-system/docs/api.md) |
| **6. Give people a screen** | 16 | The web app and portal, plus a Streamlit client that uses only the API | `/`, `/app/`, port 8501 |
| **7. Predict problems** | 17-19 | An SLA-breach risk model: honest time-based evaluation, calibration, a champion chosen on recall | **SLA risk** tool in the MasterMind AI chat |
| **8. Answer questions with AI** | 20-21 | Retrieval over the support handbook (RAG), an assistant with tools and guardrails, an MCP server for other AI apps | The MasterMind AI chat (**Ask assistant** for the full answer with sources) |
| **9. Build from a spec** | 22-25 | Specs with testable acceptance criteria, agent-sized tasks, safe changes to unfamiliar code, the capstone | `docs/specs/`, `tests/acceptance/` |
| **10. Run it like a service** | 26-30 | A non-root Docker image, staging settings with secrets as files, JSON logs and metrics, blue-green releases with rollback, backup drills and an incident runbook | `docker compose up`; `/metrics`; `docs/` |

### How one ticket moves through the system

1. A customer finds an answer on the **portal** (`/help`) or selects **Create New Ticket** and signs in.
2. The web app sends the ticket to the **API**. The API checks the sign-in, the role and every field, then saves
   the ticket and a history entry in one database transaction: either both are saved or neither is.
3. Tickets from other systems arrive as CSV, JSON or API feeds. The **pipeline** checks each row against the data
   contract, rejects bad rows with a reason, skips duplicates and loads the rest into the same tables.
4. A support agent picks the ticket up from the **dashboard**: SLA badges show what is breached or at risk, and
   every number opens exactly the tickets it counts.
5. The agent asks the **assistant** for the policy. It searches the handbook, answers only from what it found
   and shows the source; requests to ignore its rules are refused.
6. Every request writes one JSON log line with a request ID, and `/metrics` counts it, so problems can be traced.

### How we know it works

| Check | Result |
| --- | --- |
| Automated tests (ticket system) | 432 tests, run on SQLite and on PostgreSQL 18 |
| Browser tests (Chromium and Firefox) | Dashboard figures, filters, role limits and phone width, with an accessibility scan of every screen |
| Course checkers | Every checker that runs in CI passes in full, including the Docker builds and live stacks of Modules 26-29 |
| GitHub Actions | Lint, both databases, both browsers and the course checkers on every push to TEST1 and main |

### Where it is on the road to production

**Done:** PostgreSQL support, migrations, a production mode (`APP_ENV=prod` hides Swagger, closes registration,
sends HSTS and refuses oversized requests), a non-root container, staging settings that refuse unsafe values,
health checks, metrics, release and rollback tooling, and CI on every push.

**Not done yet,** so the application is **not production-ready**:
- It is not deployed: there is no server or cloud account yet.
- The assistant has only run with its offline stand-in; a real model (Claude, or Ollama for MasterMind AI) has not
  been tested end to end.
- The SLA model learned from the course's example tickets, not this desk's.
- Login limits live in one process's memory, and the team's local demo accounts share one password.

What a deployment needs, and the remaining risks, are listed in
[Before a production deployment](ticket-management-system/README.md#before-a-production-deployment).

Full setup, configuration, tests and the course checkers are in
[ticket-management-system/README.md](ticket-management-system/README.md). How every part works is in
[ticket-management-system/docs/logic.md](ticket-management-system/docs/logic.md).
