"""One place that knows where the database is.

DATABASE_URL in .env decides. Examples:
    DATABASE_URL=sqlite:///db/dev.db                                   (a file, nothing to install)
    DATABASE_URL=postgresql://app:secret@localhost:5432/appdb          (PostgreSQL)
If DATABASE_URL is not set, the app uses sqlite:///db/dev.db.
"""
import os
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine

from app.config import load_dotenv

DEFAULT_URL = "sqlite:///db/dev.db"


def with_driver(url: str) -> str:
    """postgresql://... means the psycopg 3 driver."""
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


def database_url() -> str:
    """The database address, from DATABASE_URL (or the SQLite default)."""
    load_dotenv()
    return with_driver(os.environ.get("DATABASE_URL", "").strip() or DEFAULT_URL)


def get_engine(url: str | None = None) -> Engine:
    """A SQLAlchemy engine: the object that opens connections to the database."""
    url = with_driver(url) if url else database_url()
    if url.startswith("sqlite:///") and url != "sqlite:///:memory:":
        Path(url[len("sqlite:///"):]).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(url)
    if engine.dialect.name == "sqlite":
        # SQLite checks foreign keys only when asked, once per connection.
        @event.listens_for(engine, "connect")
        def _foreign_keys_on(dbapi_connection, _record):
            dbapi_connection.execute("PRAGMA foreign_keys = ON")
    return engine
