"""Browser tests: a live server on a scratch database, driven by Playwright.

Kept out of tests/ so `uv run pytest` and the course's check_tests stay browser-free. Run them with:
    uv run --group e2e playwright install chromium      (once)
    uv run --group e2e pytest e2e
E2E_BROWSER=firefox (or webkit) picks another engine; E2E_BROWSER_CHANNEL=msedge uses an installed Edge.
"""
import logging
import os
import socket
import threading
import time

os.environ.setdefault("JWT_SECRET", "e2e-only-secret-" + "0123456789abcdef" * 3)

import httpx  # noqa: E402
import pytest  # noqa: E402
import uvicorn  # noqa: E402
from playwright.sync_api import Page, expect, sync_playwright  # noqa: E402

from app import load as app_load  # noqa: E402
from app.api.main import create_app  # noqa: E402
from app.database import get_engine  # noqa: E402
from app.schema import metadata  # noqa: E402
from app.seed import seed  # noqa: E402

PASSWORDS = {"admin": "admin-pass-1", "cleo": "cleo-pass-1", "vera": "vera-pass-1", "uma": "uma-pass-1"}


@pytest.fixture(scope="session")
def base_url(tmp_path_factory):
    """The app on a free port, over a database built the documented way: load, then seed."""
    logging.disable(logging.WARNING)
    engine = get_engine(f"sqlite:///{tmp_path_factory.mktemp('e2e') / 'e2e.db'}")
    metadata.create_all(engine)
    app_load.load(engine, app_load.DATA_FILE)
    seed(engine)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app(engine=engine), host="127.0.0.1", port=port,
                                           log_level="error", access_log=False))
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(200):
        if server.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as p:
        engine = getattr(p, os.environ.get("E2E_BROWSER", "chromium"))
        b = engine.launch(channel=os.environ.get("E2E_BROWSER_CHANNEL") or None)
        yield b
        b.close()


@pytest.fixture
def page(browser, base_url):
    """A fresh page that fails the test on any script error or console error."""
    context = browser.new_context(base_url=base_url, viewport={"width": 1366, "height": 900})
    page = context.new_page()
    problems: list[str] = []
    page.on("pageerror", lambda e: problems.append(f"page error: {e}"))
    page.on("console", lambda m: m.type == "error" and "status of 4" not in m.text and problems.append(m.text))
    yield page
    context.close()
    assert not problems, problems


def sign_in(page: Page, username: str) -> None:
    page.goto("/app/#/login")
    page.get_by_label("Username").fill(username)
    page.get_by_label("Password").fill(PASSWORDS[username])
    page.get_by_role("button", name="Sign in").click()
    expect(page.locator(".kpi").first).to_be_visible()


def api_get(base_url: str, username: str, path: str) -> dict:
    with httpx.Client(base_url=base_url) as http:
        token = http.post("/api/v2/auth/login", json={"username": username, "password": PASSWORDS[username]}).json()
        return http.get(path, headers={"Authorization": f"Bearer {token['access_token']}"}).json()
