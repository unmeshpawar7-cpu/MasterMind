"""Acceptance tests for docs/api-spec-v1.md: one test per acceptance criterion (AC).

These tests are the contract. Spec v1.1 (Module 15) added logins: the client fixture logs in (conftest.py).
After Module 14, every test must pass, whoever wrote the code: a squad member or an agent.
Run from the repository root:  uv run pytest tests/acceptance -v
"""
import pytest

api = pytest.importorskip("app.api.main", reason="waiting for the API (Module 14)")
import warnings  # noqa: E402

warnings.filterwarnings("ignore", message=".*httpx2.*")  # newer Starlette asks for httpx2; httpx works the same
from fastapi.testclient import TestClient  # noqa: E402

PREFIX = "/api/v1/tickets"
FIELDS = {"ticket_id", "customer", "estimate_hours", "opened_on", "status"}
NEW = {"ticket_id": "T-131", "customer": "Northwind", "estimate_hours": 6.5, "opened_on": "2027-01-15"}


@pytest.fixture
def client(clerk_client):
    """Spec v1.1 (Module 15) added logins: these version 1 tests call the API as cleo, a clerk."""
    return clerk_client


def test_ac1_get_one_returns_its_five_fields(client):
    r = client.get(f"{PREFIX}/T-101")
    assert r.status_code == 200
    assert set(r.json()) == FIELDS
    assert r.json()["ticket_id"] == "T-101"


def test_ac2_missing_id_is_404_not_found(client):
    r = client.get(f"{PREFIX}/T-999")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found"


def test_ac3_create_returns_201_location_and_default_status(client):
    r = client.post(PREFIX, json=NEW)
    assert r.status_code == 201
    assert r.headers["location"] == f"{PREFIX}/T-131"
    assert r.json()["status"] == "new"


def test_ac4_existing_id_is_409_conflict(client):
    r = client.post(PREFIX, json={**NEW, "ticket_id": "T-101"})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "conflict"


def test_ac5_broken_rules_are_422_with_a_detail_per_field(client):
    r = client.post(PREFIX, json={**NEW, "ticket_id": "T_131", "estimate_hours": -1, "colour": "red"})
    assert r.status_code == 422
    body = r.json()["error"]
    assert body["code"] == "validation_error"
    named = " ".join(d["field"] for d in body["details"])
    assert "ticket_id" in named and "estimate_hours" in named and "colour" in named


def test_ac6_patch_status_changes_it(client):
    r = client.patch(f"{PREFIX}/T-101", json={"status": "new"})
    assert r.status_code == 200
    assert client.get(f"{PREFIX}/T-101").json()["status"] == "new"


def test_ac7_empty_patch_is_400_bad_request(client):
    r = client.patch(f"{PREFIX}/T-101", json={})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "bad_request"


def test_ac8_pages_of_five(client):
    first = client.get(PREFIX, params={"limit": 5}).json()
    assert len(first["items"]) == 5
    assert first["total"] == 30 and first["next_offset"] == 5
    last = client.get(PREFIX, params={"limit": 5, "offset": 25}).json()
    assert last["next_offset"] is None


def test_ac9_status_filter(client):
    page = client.get(PREFIX, params={"status": "new", "limit": 100}).json()
    assert page["total"] == 13
    assert all(item["status"] == "new" for item in page["items"])


@pytest.mark.parametrize("limit", [0, 101])
def test_ac10_limit_out_of_range_is_422(client, limit):
    assert client.get(PREFIX, params={"limit": limit}).status_code == 422
