"""Production settings and operations: body limits, production defaults, HSTS, readiness, stuck pipeline runs."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, insert

from app.api.main import create_app
from app.etl import store
from app.schema import pipeline_runs

REGISTER = {"username": "newbie", "full_name": "New Person", "email": "newbie@example.com", "password": "secret-pass-1"}


@pytest.fixture
def no_dotenv(monkeypatch):
    """Keep a developer's .env out of these tests: they check the defaults, not one machine's settings."""
    import app.config
    monkeypatch.setattr(app.config, "load_dotenv", lambda *args, **kwargs: None)
    for name in ("APP_ENV", "ALLOW_REGISTRATION", "API_DOCS", "MAX_BODY_BYTES"):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_oversized_bodies_are_refused_in_the_error_shape(client, monkeypatch, engine):
    monkeypatch.setenv("MAX_BODY_BYTES", "200")
    small = TestClient(create_app(engine=engine))
    declared = small.post("/api/v2/auth/login", json={"username": "x" * 400, "password": "y"})
    assert declared.status_code == 413 and declared.json()["error"]["code"] == "payload_too_large"
    streamed = small.post("/api/v2/auth/login", content=b"x" * 400,
                          headers={"Content-Type": "application/json", "Transfer-Encoding": "chunked"})
    assert streamed.status_code == 413 and streamed.json()["error"]["code"] == "payload_too_large"
    assert small.post("/api/v2/auth/login", json={"username": "x", "password": "y"}).status_code == 401


def test_development_keeps_docs_and_registration_without_hsts(client):
    assert client.get("/docs").status_code == 200 and client.get("/openapi.json").status_code == 200
    assert "strict-transport-security" not in client.get("/health").headers
    assert client.post("/api/v2/auth/register", json=REGISTER).status_code == 201


@pytest.fixture
def prod(no_dotenv, engine):
    no_dotenv.setenv("APP_ENV", "prod")
    return TestClient(create_app(engine=engine))


def test_production_hides_docs_closes_registration_and_sends_hsts(prod):
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert prod.get(path).status_code == 404, path
    refused = prod.post("/api/v2/auth/register", json=REGISTER)
    assert refused.status_code == 403 and "turned off" in refused.json()["error"]["message"]
    assert prod.get("/health").headers["strict-transport-security"].startswith("max-age=31536000")


def test_production_can_switch_docs_and_registration_back_on(no_dotenv, engine):
    no_dotenv.setenv("APP_ENV", "prod")
    no_dotenv.setenv("API_DOCS", "true")
    no_dotenv.setenv("ALLOW_REGISTRATION", "true")
    app = TestClient(create_app(engine=engine))
    assert app.get("/docs").status_code == 200
    assert app.post("/api/v2/auth/register", json=REGISTER).status_code == 201


def test_readiness_checks_the_database(client, tmp_path):
    assert client.get("/health/ready").json() == {"status": "ok", "database": "ok"}
    broken = create_engine(f"sqlite:///{tmp_path}/missing/dir/none.db")   # the folder does not exist
    down = TestClient(create_app(engine=broken))
    assert down.get("/health/ready").status_code == 503
    assert down.get("/health").status_code == 200                          # still alive, just not ready


def _run(conn, minutes_ago: int, status: str = "running") -> int:
    started = datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)
    return conn.execute(insert(pipeline_runs).values(
        source_kind="csv", source_name="feed.csv", source_checksum="c" * 64, status=status, strict=False,
        completed_stages=[], log=[], started_at=started)).inserted_primary_key[0]


def test_runs_stuck_in_running_are_reported_not_changed(engine, client, as_user):
    with engine.begin() as conn:
        stuck, fresh = _run(conn, 120), _run(conn, 5)
        finished = _run(conn, 300, status="succeeded")
    with engine.connect() as conn:
        assert store.stale_runs(conn, timedelta(minutes=60)) == [stuck]
        assert store.get_run(conn, stuck)["status"] == "running"            # only reported
    summary = client.get("/api/v2/pipeline/summary", headers=as_user("admin")).json()
    assert summary["stale_runs"] == [stuck] and summary["stale_after_minutes"] == 60
    assert fresh not in summary["stale_runs"] and finished not in summary["stale_runs"]
