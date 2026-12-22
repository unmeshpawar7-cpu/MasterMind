"""The landing page's public overview: real totals, no sign-in, nothing that identifies a ticket or a person."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from app.api.main import create_app
from app.schema import categories, tickets

URL = "/api/v2/public/overview"
SWITCHES = ("APP_ENV", "PUBLIC_STATS", "ALLOW_REGISTRATION", "API_DOCS")


@pytest.fixture
def no_dotenv(monkeypatch):
    """Check the defaults, not one machine's .env."""
    import app.config
    monkeypatch.setattr(app.config, "load_dotenv", lambda *args, **kwargs: None)
    for name in SWITCHES:
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_needs_no_sign_in_and_counts_every_ticket(client, engine, no_dotenv):
    body = client.get(URL)
    assert body.status_code == 200
    data = body.json()
    with engine.connect() as conn:
        by_status = dict(conn.execute(select(tickets.c.status, func.count()).group_by(tickets.c.status)).all())
    total = sum(by_status.values())
    unresolved = by_status.get("new", 0) + by_status.get("in_progress", 0) + by_status.get("pending", 0)
    assert data["tickets"] == {"total": total, "unresolved": unresolved, "resolved": total - unresolved}
    assert data["tickets"]["resolved"] == by_status.get("resolved", 0) + by_status.get("closed", 0)
    assert total > 0


def test_lists_only_active_categories_with_their_ticket_counts(client, engine, no_dotenv):
    with engine.begin() as conn:
        hidden = conn.execute(select(categories.c.category_id, categories.c.name).limit(1)).one()
        conn.execute(update(categories).where(categories.c.category_id == hidden.category_id).values(is_active=False))
        counts = dict(conn.execute(select(tickets.c.category_id, func.count()).group_by(tickets.c.category_id)).all())
        active = conn.execute(select(categories.c.category_id).where(categories.c.is_active.is_(True))).scalars().all()
    listed = client.get(URL).json()["categories"]
    assert sorted(c["category_id"] for c in listed) == sorted(active)
    assert hidden.name not in {c["name"] for c in listed}
    assert all(c["tickets"] == counts.get(c["category_id"], 0) for c in listed)


def test_shows_nothing_that_identifies_a_ticket_or_a_person(client, no_dotenv):
    data = client.get(URL).json()
    assert set(data) == {"tickets", "categories", "sla_target_hours", "registration_open", "api_docs"}
    assert set(data["tickets"]) == {"total", "unresolved", "resolved"}
    assert all(set(c) == {"category_id", "name", "description", "tickets"} for c in data["categories"])
    assert "T-" not in client.get(URL).text


def test_follows_the_sla_targets_an_admin_sets(client, as_user, no_dotenv):
    assert client.get(URL).json()["sla_target_hours"]["critical"] == 4.0
    changed = client.put("/api/v2/sla-targets", json={"critical": 2}, headers=as_user("admin"))
    assert changed.status_code == 200
    assert client.get(URL).json()["sla_target_hours"] == {"low": 72.0, "medium": 24.0, "high": 8.0, "critical": 2.0}


def test_public_stats_off_hides_the_totals_but_keeps_the_page_working(client, no_dotenv):
    no_dotenv.setenv("PUBLIC_STATS", "false")
    data = client.get(URL).json()
    assert data["tickets"] is None
    assert data["categories"] and all(c["tickets"] is None for c in data["categories"])
    assert set(data["sla_target_hours"]) == {"low", "medium", "high", "critical"}


def test_production_hides_the_totals_unless_switched_on(engine, no_dotenv):
    no_dotenv.setenv("APP_ENV", "prod")
    prod = TestClient(create_app(engine=engine))
    data = prod.get(URL).json()
    assert data["tickets"] is None and data["registration_open"] is False and data["api_docs"] is False
    no_dotenv.setenv("PUBLIC_STATS", "true")
    assert prod.get(URL).json()["tickets"]["total"] > 0


def test_tells_the_page_whether_registration_and_docs_are_open(client, no_dotenv):
    assert client.get(URL).json()["registration_open"] is True
    no_dotenv.setenv("ALLOW_REGISTRATION", "false")
    no_dotenv.setenv("API_DOCS", "false")
    data = client.get(URL).json()
    assert data["registration_open"] is False and data["api_docs"] is False
