"""Shared fixtures. pytest hands these to any test that names them as a parameter."""
import copy
import os

import pytest

from app import models, sample_data

# A throwaway signing secret for the tests (a real one lives only in .env).
os.environ.setdefault("JWT_SECRET", "test-only-secret-" + "0123456789abcdef" * 3)
os.environ.setdefault("LOG_LEVEL", "WARNING")


@pytest.fixture
def rows() -> list[dict]:
    """A fresh copy of the 8 sample rows (5 good, 3 bad) for every test."""
    return copy.deepcopy(sample_data.ROWS)


@pytest.fixture
def good_row(rows) -> dict:
    """One valid row: the first sample row."""
    return rows[0]


@pytest.fixture
def records(rows) -> list:
    """The 5 good records parsed from the sample rows."""
    good, _errors = models.load_all(rows)
    return good


# ---------------------------------------------------------------- the application (API v2 and the UI)

@pytest.fixture
def engine(tmp_path):
    """A fresh database with every table, the 30 course tickets and the seed data.

    SQLite in a temporary folder by default. Set TEST_DATABASE_URL to run the suite on PostgreSQL;
    that database is wiped for every test, so never point it at real data.
    """
    from app import load
    from app.database import get_engine
    from app.schema import metadata
    from app.seed import seed

    db = get_engine(os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{tmp_path / 'test.db'}")
    metadata.drop_all(db)
    metadata.create_all(db)
    load.load(db)
    seed(db)
    yield db
    db.dispose()


@pytest.fixture
def client(engine):
    from fastapi.testclient import TestClient

    from app.api.main import create_app

    return TestClient(create_app(engine=engine))


@pytest.fixture
def as_user(engine):
    """Authorization headers for an account, without paying for a password check in every test."""
    from app.api.repositories import users as users_repo
    from app.api.security import create_access_token

    def headers(username: str) -> dict:
        with engine.connect() as conn:
            account = users_repo.get_by_username(conn, username)
        return {"Authorization": f"Bearer {create_access_token(account)}"}

    return headers


@pytest.fixture
def user_id(engine):
    from app.api.repositories import users as users_repo

    def lookup(username: str) -> int:
        with engine.connect() as conn:
            return users_repo.get_by_username(conn, username)["user_id"]

    return lookup
