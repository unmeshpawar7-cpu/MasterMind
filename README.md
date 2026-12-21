# MasterMind

Team MasterMind's project for the *Zero to Production* programme: a **support ticket management system**
built by following Modules 3 to 21, from Python basics to a deployed model and an LLM assistant.

| Folder | What is in it |
| --- | --- |
| [ticket-management-system/](ticket-management-system/) | The application: data pipeline, REST API, web UI, Streamlit UI, SLA-risk model and assistant |
| [presentation/](presentation/) | The competition deck (PowerPoint) |

## Start here

```bash
cd ticket-management-system
uv sync
uv run alembic upgrade head && uv run python -m app.load && uv run python -m app.seed   # database + demo data
uv run uvicorn app.api.main:app --port 8000                   # then open http://127.0.0.1:8000/app
```

Full setup, configuration, tests and the course checkers are in
[ticket-management-system/README.md](ticket-management-system/README.md). How every part works is in
[ticket-management-system/LOGIC.md](ticket-management-system/LOGIC.md).
