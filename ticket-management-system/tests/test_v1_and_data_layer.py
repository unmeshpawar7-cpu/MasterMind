"""v1 keeps its promises next to v2, and the data layer (Modules 7 and 12) keeps working with the new columns."""
from datetime import date

import pytest

from sqlalchemy import select, text

from app.api.repository import SqlRepository
from app.pipeline import upsert_rows
from app.schema import tickets
from app.seed import seed

V1 = "/api/v1/tickets"
NEW = {"ticket_id": "T-131", "customer": "Northwind", "estimate_hours": 6.5, "opened_on": "2027-01-15"}


def test_v1_contract_with_roles(client, as_user):
    assert client.get(V1, headers=as_user("vera")).json()["total"] == 30
    assert client.get(V1, headers=as_user("uma")).status_code == 403        # requesters use v2
    assert client.post(V1, headers=as_user("vera"), json=NEW).status_code == 403
    created = client.post(V1, headers=as_user("cleo"), json=NEW)
    assert created.status_code == 201 and created.headers["location"] == f"{V1}/T-131"
    assert client.post(V1, headers=as_user("cleo"), json=NEW).json()["error"]["code"] == "conflict"
    assert client.patch(f"{V1}/T-131", headers=as_user("cleo"), json={}).status_code == 400
    assert client.get(f"{V1}/T-999", headers=as_user("vera")).json() == {"error": {"code": "not_found", "message": "T-999 not found"}}


def test_v1_tickets_show_up_in_v2_with_defaults(client, as_user):
    client.post(V1, headers=as_user("cleo"), json=NEW)
    ticket = client.get("/api/v2/tickets/T-131", headers=as_user("cleo")).json()
    assert (ticket["title"], ticket["priority"], ticket["reporter"]) == (None, "medium", None)


def test_openapi_keeps_the_v1_shapes(client):
    schemas = client.get("/openapi.json").json()["components"]["schemas"]
    assert sorted(schemas["TicketOut"]["properties"]) == ["customer", "estimate_hours", "opened_on", "status", "ticket_id"]
    assert "TicketDetail" in schemas


def test_pipeline_upsert_keeps_ticket_management_fields(engine):
    """Module 12's upsert owns only the source's columns; titles, priorities and assignees survive a rerun."""
    with engine.connect() as conn:
        before = dict(conn.execute(select(tickets).where(tickets.c.ticket_id == "T-101")).mappings().one())
    row = {"ticket_id": "T-101", "customer_id": before["customer_id"], "estimate_hours": 99.0,
           "opened_on": before["opened_on"], "status": "resolved"}
    for _ in range(2):                                   # the same rows twice give the same table
        with engine.begin() as conn:
            upsert_rows(conn, [row])
    with engine.connect() as conn:
        after = dict(conn.execute(select(tickets).where(tickets.c.ticket_id == "T-101")).mappings().one())
    assert (after["status"], after["estimate_hours"]) == ("resolved", 99.0)
    for column in ("title", "priority", "category_id", "reporter_id", "assignee_id", "created_at"):
        assert after[column] == before[column]


def test_course_repository_still_works_on_the_new_schema(engine):
    repo = SqlRepository(engine)
    added = repo.add({"ticket_id": "T-140", "customer": "Riverside Gym", "estimate_hours": 2.0,
                      "opened_on": date(2027, 1, 2), "status": "new"})
    assert added["customer"] == "Riverside Gym"
    assert repo.update("T-140", {"status": "resolved"})["status"] == "resolved"


def test_seed_is_safe_to_run_again(engine):
    again = seed(engine)
    assert again == {"accounts_created": [], "categories_added": 0, "tickets_filled": 0, "comments_added": 0,
                     "dates_fixed": []}


def test_load_refuses_to_wipe_app_data_unless_forced(engine):
    from app import load
    with pytest.raises(load.AppDataPresent):      # the seed added comments
        load.load(engine)
    load.load(engine, force=True)
    with engine.connect() as conn:
        assert load.app_data(conn) == {"tickets raised in the app": 0, "comments": 0}
        assert conn.execute(text("SELECT COUNT(*) FROM ticket_activity")).scalar_one() == 0


def test_ingest_quarantines_every_row_without_an_id(tmp_path, monkeypatch):
    from app import ingest
    monkeypatch.chdir(tmp_path)
    rows = ["ticket_id,customer,estimate_hours,opened_on,status,exported_at"]
    rows += [f"T-{n:03d},Acme,2,2026-12-01,new,2026-12-15T08:00:00" for n in range(1, 4)]
    rows += [",Acme,2,2026-12-01,new,2026-12-15T08:00:00"] * 3
    (tmp_path / "batch.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    result = ingest.run(tmp_path / "batch.csv", as_of="2026-12-15T09:00:00")
    assert (result["metrics"]["row_count"], result["accepted"], result["quarantined"]) == (6, 3, 3)
