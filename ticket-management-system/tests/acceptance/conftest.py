"""Shared fixtures for the acceptance tests (Module 23).

Module 15 added logins and the database. Acceptance tests run the API in memory (the Module 14 Store,
loaded from the data file) and log in as the training users from config/users.json.
"""
import os
import warnings

import pytest

os.environ.setdefault("JWT_SECRET", "acceptance-tests-only-" + "0" * 32)   # a throwaway secret if .env has none
warnings.filterwarnings("ignore", message=".*httpx2.*")  # newer Starlette asks for httpx2; httpx works the same
PASSWORDS = {"vera": "vera-pass-1", "cleo": "cleo-pass-1"}   # training users only: vera is a viewer, cleo a clerk


def pytest_configure(config):
    config.addinivalue_line("filterwarnings", "ignore:.*httpx2.*")


def _client(rows=None):
    from fastapi.testclient import TestClient
    from app.api.main import create_app
    from app.api.store import Store
    return TestClient(create_app(Store(rows) if rows is not None else Store.from_csv()))


def login(client, user: str) -> dict:
    """Authorization headers for one of the training users."""
    r = client.post("/token", data={"username": user, "password": PASSWORDS[user]})
    assert r.status_code == 200, f"login as {user} failed: {r.status_code}"
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def anon_client():
    """A fresh API on a fresh copy of the data; nobody logged in."""
    return _client()


@pytest.fixture
def clerk_client():
    """A fresh API, called as cleo (clerk: may read and change)."""
    c = _client()
    c.headers.update(login(c, "cleo"))
    return c


@pytest.fixture
def make_client():
    """make_client(rows=None, user=None): a fresh API on the training data (or only the rows you give),
    logged in as user ("vera" or "cleo") if you name one."""
    def make(rows=None, user=None):
        c = _client(rows)
        if user:
            c.headers.update(login(c, user))
        return c
    return make


@pytest.fixture
def viewer_client():
    """A fresh API, called as vera (viewer: may only read)."""
    c = _client()
    c.headers.update(login(c, "vera"))
    return c
