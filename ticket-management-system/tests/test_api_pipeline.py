"""Pipeline monitoring and ticket analytics through API v2, checked against the database."""
from datetime import date, datetime, timezone

import pytest
from sqlalchemy import func, select, update

from app.etl import runner
from app.schema import pipeline_runs, tickets

URL = "/api/v2/pipeline"
FEED = ("ticket_id,customer,estimate_hours,opened_on,status,exported_at\n"
        "T-930,Acme,2,2026-12-01,new,2026-12-15T08:00:00\n"
        "T-930,Acme,2,2026-12-01,new,2026-12-15T08:00:00\n"
        "T-931,Acme,2,2026-12-01,waiting,2026-12-15T08:00:00\n"
        "T-932,Acme,3,2026-12-01,new,2026-12-15T08:00:00\n"
        "T-933,Acme,1,2026-12-01,new,2026-12-15T08:00:00\n")    # validity 3 of 4 passes the 0.7 gate


@pytest.fixture
def workdir(tmp_path, monkeypatch):
    """Sources live under data/ relative to the working folder, as in the repository."""
    (tmp_path / "data" / "inbox").mkdir(parents=True)
    (tmp_path / "data" / "inbox" / "feed.csv").write_text(FEED, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(runner, "STAGE_ROOT", tmp_path / "stage")
    return tmp_path


@pytest.mark.parametrize("path", ["/summary", "/sources", "/runs", "/runs/1", "/runs/1/rejections"])
def test_only_admins_see_the_pipeline(client, as_user, path):
    assert client.get(URL + path).status_code == 401
    assert client.get(URL + path, headers=as_user("cleo")).status_code == 403


def test_an_admin_runs_a_source_and_follows_it(client, as_user, engine, workdir):
    admin = as_user("admin")
    sources = client.get(f"{URL}/sources", headers=admin).json()
    assert [(s["path"], s["kind"], s["loaded_by_run"]) for s in sources] == [("data/inbox/feed.csv", "csv", None)]

    r = client.post(f"{URL}/runs", headers=admin, json={"source": "data/inbox/feed.csv"})
    assert r.status_code == 201 and r.headers["location"] == f"{URL}/runs/{r.json()['run_id']}"
    run = r.json()
    assert (run["status"], run["records_read"], run["duplicates"], run["rejected"], run["inserted"],
            run["triggered_by_username"]) == ("succeeded", 5, 1, 1, 3, "admin")
    assert client.get(f"{URL}/sources", headers=admin).json()[0]["loaded_by_run"] == run["run_id"]

    page = client.get(f"{URL}/runs/{run['run_id']}/rejections", headers=admin, params={"kind": "contract"}).json()
    assert [(x["row_number"], x["rule"], x["record"]["status"]) for x in page["items"]] == [(3, "contract:status", "waiting")]
    assert client.get(f"{URL}/runs", headers=admin, params={"status": "succeeded"}).json()["total"] == 1

    summary = client.get(f"{URL}/summary", headers=admin).json()
    with engine.connect() as conn:
        read = conn.execute(select(func.sum(pipeline_runs.c.records_read))).scalar_one()
    assert summary["totals"]["records_read"] == read == 5
    assert {(x["rule"], x["n"]) for x in summary["rejections_by_rule"]} == {("exact_repeat", 1), ("contract:status", 1)}

    detail = client.get(f"/api/v2/tickets/T-930/activity", headers=admin).json()
    assert detail[-1]["action"] == "imported" and detail[-1]["actor"] is None


def test_run_requests_are_checked(client, as_user, workdir):
    admin = as_user("admin")
    for source in ("../pyproject.toml", "data/inbox/missing.csv", "src/app/schema.py"):
        r = client.post(f"{URL}/runs", headers=admin, json={"source": source})
        assert r.status_code == 400, source
    assert client.post(f"{URL}/runs", headers=admin, json={"source": "data/inbox/feed.csv", "extra": 1}).status_code == 422
    assert client.get(f"{URL}/runs/999", headers=admin).status_code == 404
    run = client.post(f"{URL}/runs", headers=admin, json={"source": "data/inbox/feed.csv"}).json()
    assert client.post(f"{URL}/runs/{run['run_id']}/resume", headers=admin).status_code == 409


def test_a_failed_run_is_resumed_through_the_api(client, as_user, engine, workdir):
    failed = runner.start_run("data/inbox/feed.csv", engine, fail_at="load")
    r = client.post(f"{URL}/runs/{failed['run_id']}/resume", headers=as_user("admin"))
    assert r.status_code == 200 and r.json()["status"] == "succeeded" and r.json()["inserted"] == 3


def test_analytics_match_the_database(client, as_user, engine):
    agent, uma = as_user("cleo"), as_user("uma")
    created = client.post("/api/v2/tickets", headers=uma, json={"title": "Monitor flickers"}).json()
    client.patch(f"/api/v2/tickets/{created['ticket_id']}", headers=agent, json={"status": "resolved"})

    data = client.get("/api/v2/dashboard/analytics", headers=agent).json()
    with engine.connect() as conn:
        total = conn.execute(select(func.count()).select_from(tickets)).scalar_one()
        still_open = conn.execute(select(func.count()).select_from(tickets)
                                  .where(tickets.c.status.in_(("new", "in_progress", "pending")))).scalar_one()
    assert data["scope"] == "all" and len(data["weeks"]) == 8
    assert data["weeks"][-1]["week_start"] <= date.today().isoformat()
    assert sum(w["created"] for w in data["weeks"]) == total          # every ticket was created this week
    assert sum(b["value"] for b in data["backlog_age"]) == still_open
    assert sum(c["value"] for c in data["by_category"]) == total
    assert data["resolution"]["resolved_tickets"] >= 1 and data["resolution"]["average_hours"] >= 0

    mine = client.get("/api/v2/dashboard/analytics", headers=uma).json()
    with engine.connect() as conn:
        own = conn.execute(select(func.count()).select_from(tickets)
                           .where(tickets.c.reporter_id == created["reporter"]["user_id"])).scalar_one()
    assert mine["scope"] == "mine" and sum(c["value"] for c in mine["by_category"]) == own


def test_analytics_count_only_the_last_eight_weeks_and_follow_the_filters(client, as_user, engine):
    agent = as_user("cleo")
    before = client.get("/api/v2/dashboard/analytics", headers=agent).json()
    with engine.begin() as conn:
        conn.execute(update(tickets).where(tickets.c.ticket_id == "T-101")
                     .values(created_at=datetime(2020, 1, 6, tzinfo=timezone.utc)))
    after = client.get("/api/v2/dashboard/analytics", headers=agent).json()
    assert sum(w["created"] for w in after["weeks"]) == sum(w["created"] for w in before["weeks"]) - 1
    assert after["backlog_age"] == before["backlog_age"] and after["by_category"] == before["by_category"]

    high = client.get("/api/v2/dashboard/analytics", headers=agent, params={"priority": "high"}).json()
    with engine.connect() as conn:
        n_high = conn.execute(select(func.count()).select_from(tickets).where(tickets.c.priority == "high")).scalar_one()
    assert high["filters"]["priority"] == "high" and sum(c["value"] for c in high["by_category"]) == n_high
    assert client.get("/api/v2/dashboard/analytics", headers=agent, params={"priority": "urgent"}).status_code == 422
