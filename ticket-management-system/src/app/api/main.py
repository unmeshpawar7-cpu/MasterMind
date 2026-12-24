"""The Ticket Management System API: the app factory.

Run it (from the repository root):   uv run uvicorn app.api.main:app --reload
Then open http://127.0.0.1:8000/          (the web UI)
     or   http://127.0.0.1:8000/docs      (the OpenAPI contract; use Authorize to log in)
Needs JWT_SECRET in .env (see .env.example) and a migrated database (uv run alembic upgrade head).

- /api/v1/tickets  the course contract (Modules 14 and 15), unchanged
- /api/v2/...      ticket management: accounts, tickets, comments, categories, dashboards, activity
- /api/v1/tickets/score   Module 19: the deployed model scores one ticket's SLA risk
- /api/v1/assistant/ask   Module 21: the assistant (read-only tools, guardrails, gateway, traces)
- /api/v1/tickets/summary Module 23: counts by status, estimate total, tickets needing attention
- /metrics        Module 28: RED metrics by route (Prometheus format); every request logs one JSON line
- /token           OAuth2 password login, used by /docs
- /app/            the browser UI (static files, no build step)
"""
import logging
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from app import observability
from app import settings as app_settings
from app.api import openapi_docs, v2
from app.api.assistant import router as assistant_router
from app.api.services.auth import bootstrap_login_allowed, only_training_accounts
from app.api.errors import CODES, ErrorBody, ErrorDetail, register_error_handlers  # noqa: F401 (re-exported)
from app.api.middleware import register_middleware
from app.api.portal import router as portal_router
from app.api.repositories import users as users_repo
from app.api.repository import SqlRepository
from app.api.scoring import router as scoring_router
from app.api.summary import router as summary_router
from app.api.services.login_limiter import LoginLimiter
from app.api.store import Store
from app.api.v1 import PREFIX, Page, TicketIn, TicketOut, TicketUpdate  # noqa: F401 (the v1 contract's models)
from app.api.v1 import router as v1_router
from app.config import get_settings
from app.database import get_engine

WEB_DIR = Path(__file__).resolve().parent.parent / "web"
log = logging.getLogger("app")


def account_lookup(engine: Engine):
    """How security.current_user finds the account behind a token."""
    def lookup(username: str) -> dict | None:
        with engine.connect() as conn:
            return users_repo.get_by_username(conn, username)
    return lookup


def create_app(store: Store | SqlRepository | None = None, engine: Engine | None = None) -> FastAPI:
    """Build the app. Tests pass their own store or engine; the default is the database in DATABASE_URL."""
    if store is None and engine is None:   # a real start: refuse unsafe settings (tests pass their own database)
        app_settings.load()
    settings = get_settings()
    observability.setup_logging(settings["log_level"])   # Module 28: one JSON line per log record
    engine = engine or getattr(store, "engine", None) or get_engine()
    app = FastAPI(title="Ticket Management System API", version="2.0.0",
                  description=openapi_docs.description(settings["environment"],
                                                    bootstrap_login_allowed() and only_training_accounts(engine)),
                  openapi_tags=openapi_docs.TAGS, contact=openapi_docs.CONTACT,
                  swagger_ui_parameters=openapi_docs.SWAGGER_UI_PARAMETERS,
                  docs_url="/docs" if settings["api_docs"] else None,
                  redoc_url="/redoc" if settings["api_docs"] else None,
                  openapi_url="/openapi.json" if settings["api_docs"] else None)
    app.state.engine = engine
    app.state.store = store or SqlRepository(engine)
    app.state.account_lookup = account_lookup(engine)
    app.state.login_limiter = LoginLimiter(settings["login_max_failures"], settings["login_window_seconds"])
    register_error_handlers(app)
    register_middleware(app)
    # Module 16: browser apps on the origins in CORS_ORIGINS may call the API (outermost, so it answers preflights).
    app.add_middleware(CORSMiddleware, allow_origins=settings["cors_origins"], allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
                       allow_headers=["Authorization", "Content-Type"])

    @app.get("/health", tags=["health"])
    def health() -> dict:
        """Liveness: the process answers."""
        return {"status": "ok"}

    @app.get("/health/ready", tags=["health"], responses={503: {"description": "The database cannot be reached"}})
    def ready() -> JSONResponse:
        """Readiness: the database answers too. For a load balancer or a monitor."""
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
        except SQLAlchemyError:
            return JSONResponse({"status": "unavailable", "database": "unreachable"}, status_code=503)
        return JSONResponse({"status": "ok", "database": "ok"})

    app.include_router(summary_router)     # Module 23: GET /api/v1/tickets/summary (before /tickets/{id})
    app.include_router(scoring_router)     # Module 19: POST /api/v1/tickets/score (before v1's /tickets/{id} routes)
    app.include_router(v1_router)
    app.include_router(v2.router)
    app.include_router(assistant_router)   # Module 21: POST /api/v1/assistant/ask

    if WEB_DIR.is_dir():
        app.mount("/app", StaticFiles(directory=WEB_DIR, html=True), name="web")

        app.include_router(portal_router)  # the public support portal at / and /help: server HTML, no JavaScript

    observability.instrument(app)          # Module 28: request IDs, JSON logs, /metrics, traces
    return app


app = create_app()
