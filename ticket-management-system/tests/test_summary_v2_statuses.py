"""The v1 summary on a database with version 2's statuses: its counts still add up to the total (AC-2)."""
from fastapi.testclient import TestClient

from app.api.main import create_app
from app.api.store import Store


def row(ticket_id: str, status: str) -> dict:
    return {"ticket_id": ticket_id, "customer": "Acme", "estimate_hours": 2.5, "opened_on": "2026-12-01", "status": status}


def test_pending_and_closed_are_counted_so_the_counts_add_up():
    rows = [row("T-001", "new"), row("T-002", "in_progress"), row("T-003", "pending"), row("T-004", "resolved"),
            row("T-005", "closed"), row("T-006", "closed")]
    client = TestClient(create_app(Store(rows)))
    token = client.post("/token", data={"username": "vera", "password": "vera-pass-1"}).json()["access_token"]
    body = client.get("/api/v1/tickets/summary", headers={"Authorization": f"Bearer {token}"}).json()
    assert body["total"] == 6
    assert body["by_status"] == {"new": 1, "in_progress": 2, "resolved": 3}
    assert sum(body["by_status"].values()) == body["total"]
    assert body["attention"] == ["T-001"]
