"""Acceptance tests for docs/specs/summary.md: one test per acceptance criterion.

The whole file is skipped until src/app/api/summary.py exists (tasks T5 and T6).
Fixtures (clients, logins) are in tests/acceptance/conftest.py.
Run from the repository root:  uv run pytest tests/acceptance/test_summary.py -v
"""
import pytest

pytest.importorskip("app.api.summary", reason="waiting for the summary endpoint (tasks T5 and T6)")

URL = "/api/v1/tickets/summary"
STATUSES = ('new', 'in_progress', 'resolved')


def test_summary_ac1_total(viewer_client):
    r = viewer_client.get(URL)
    assert r.status_code == 200
    assert r.json()["total"] == 30


def test_summary_ac5_no_token_is_401(anon_client):
    r = anon_client.get(URL)
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "unauthorized"


def test_summary_ac2_one_count_per_status(viewer_client):
    body = viewer_client.get(URL).json()
    assert set(body["by_status"]) == set(STATUSES)
    assert sum(body["by_status"].values()) == body["total"]


def test_summary_ac2_missing_status_shows_zero(make_client):
    from app.api.store import Store
    small = make_client(Store.from_csv().list("new")[:2], user="vera")
    body = small.get(URL).json()
    assert body["total"] == 2
    assert body["by_status"] == {s: (2 if s == "new" else 0) for s in STATUSES}


def test_summary_ac3_total_rounded(viewer_client):
    assert viewer_client.get(URL).json()["total_estimate_hours"] == 679.6


def test_summary_ac4_attention_ids_sorted(viewer_client):
    ids = viewer_client.get(URL).json()["attention"]
    assert len(ids) == 13
    assert ids == sorted(ids)
    assert ids[0] == "T-102"


def test_summary_ac6_shows_a_change(clerk_client):
    before = clerk_client.get(URL).json()["by_status"]
    r = clerk_client.patch("/api/v1/tickets/T-101", json={"status": "new"})
    assert r.status_code == 200
    after = clerk_client.get(URL).json()["by_status"]
    assert after["new"] == before["new"] + 1
    assert after["in_progress"] == before["in_progress"] - 1
