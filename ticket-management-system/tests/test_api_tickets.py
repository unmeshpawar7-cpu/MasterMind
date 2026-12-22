"""Tickets in API v2: create, read, search, change, assign, delete, and who may do what."""
import pytest

URL = "/api/v2/tickets"


def create(client, headers, **body):
    r = client.post(URL, headers=headers, json={"title": "Printer on fire", **body})
    assert r.status_code == 201, r.text
    return r.json()


def test_a_requester_raises_a_ticket(client, as_user):
    r = client.post(URL, headers=as_user("uma"), json={"title": "  VPN is down  ", "priority": "high"})
    assert r.status_code == 201
    ticket = r.json()
    assert r.headers["location"] == f"{URL}/{ticket['ticket_id']}"
    assert ticket["ticket_id"] == "T-1000"              # generated IDs start above the source range
    assert ticket["title"] == "VPN is down"
    assert (ticket["status"], ticket["priority"], ticket["customer"]) == ("new", "high", "Uma User")
    assert ticket["reporter"]["username"] == "uma" and ticket["assignee"] is None
    assert create(client, as_user("uma"))["ticket_id"] == "T-1001"


@pytest.mark.parametrize("field, value", [("status", "pending"), ("customer", "Northwind"),
                                          ("estimate_hours", 3), ("assignee_id", 2)])
def test_only_agents_set_agent_fields_on_create(client, as_user, field, value):
    r = client.post(URL, headers=as_user("uma"), json={"title": "Needs help", field: value})
    assert r.status_code == 403
    assert client.post(URL, headers=as_user("cleo"), json={"title": "Needs help", field: value}).status_code == 201


@pytest.mark.parametrize("body", [{}, {"title": "ab"}, {"title": "x" * 201}, {"title": "Fine", "priority": "urgent"},
                                  {"title": "Fine", "surprise": 1}, {"title": "Fine", "estimate_hours": -1}])
def test_invalid_tickets_are_refused(client, as_user, body):
    r = client.post(URL, headers=as_user("cleo"), json=body)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"


def test_requesters_see_only_their_own_tickets(client, as_user):
    mine = client.get(URL, headers=as_user("uma"), params={"limit": 100}).json()
    assert mine["total"] == 6 and all(t["reporter"]["username"] == "uma" for t in mine["items"])
    assert client.get(URL, headers=as_user("vera"), params={"limit": 100}).json()["total"] == 30
    other = next(t["ticket_id"] for t in client.get(URL, headers=as_user("vera"), params={"limit": 100}).json()["items"]
                 if not t["reporter"])
    assert client.get(f"{URL}/{other}", headers=as_user("uma")).status_code == 404   # no hint that it exists


def test_search_filters_sorting_and_paging(client, as_user):
    agent = as_user("cleo")
    vpn = client.get(URL, headers=agent, params={"q": "VPN"}).json()
    assert vpn["total"] == 3 and all("VPN" in t["title"] for t in vpn["items"])
    assert client.get(URL, headers=agent, params={"q": "northwind"}).json()["total"] > 0
    assert client.get(URL, headers=agent, params={"q": "T-101"}).json()["items"][0]["ticket_id"] == "T-101"
    assert client.get(URL, headers=agent, params={"status": "new"}).json()["total"] == 13
    critical = client.get(URL, headers=agent, params={"priority": "critical", "limit": 100}).json()
    assert critical["items"] and {t["priority"] for t in critical["items"]} == {"critical"}
    by_priority = client.get(URL, headers=agent, params={"sort": "priority", "order": "desc", "limit": 100}).json()
    ranks = ["low", "medium", "high", "critical"]
    assert [ranks.index(t["priority"]) for t in by_priority["items"]] == sorted(
        (ranks.index(t["priority"]) for t in by_priority["items"]), reverse=True)
    page = client.get(URL, headers=agent, params={"limit": 7, "offset": 28}).json()
    assert (len(page["items"]), page["next_offset"]) == (2, None)
    assert client.get(URL, headers=agent, params={"limit": 7}).json()["next_offset"] == 7
    assert client.get(URL, headers=agent, params={"limit": 0}).status_code == 422
    assert client.get(URL, headers=agent, params={"sort": "password"}).status_code == 422


def test_assignee_and_open_filters(client, as_user, user_id):
    agent = as_user("cleo")
    mine = client.get(URL, headers=agent, params={"assignee": "me", "limit": 100}).json()
    assert mine["total"] > 0 and all(t["assignee"]["username"] == "cleo" for t in mine["items"])
    none = client.get(URL, headers=agent, params={"assignee": "none", "limit": 100}).json()
    assert all(t["assignee"] is None for t in none["items"])
    sams = client.get(URL, headers=agent, params={"assignee": str(user_id("sam")), "limit": 100}).json()
    assert all(t["assignee"]["username"] == "sam" for t in sams["items"])
    open_only = client.get(URL, headers=agent, params={"open_only": True, "limit": 100}).json()
    assert {t["status"] for t in open_only["items"]} <= {"new", "in_progress", "pending"}
    assert client.get(URL, headers=agent, params={"assignee": "everyone"}).status_code == 422


@pytest.mark.parametrize("q", ["%", "_", "' OR '1'='1", "T-1%"])
def test_search_text_is_taken_literally(client, as_user, q):
    r = client.get(URL, headers=as_user("cleo"), params={"q": q})
    assert r.status_code == 200 and r.json()["total"] == 0


def test_agent_changes_are_logged_field_by_field(client, as_user, user_id):
    agent = as_user("cleo")
    r = client.patch(f"{URL}/T-102", headers=agent,
                     json={"status": "pending", "priority": "critical", "assignee_id": user_id("sam"), "notes": "VIP"})
    assert r.status_code == 200
    ticket = r.json()
    assert (ticket["status"], ticket["priority"], ticket["assignee"]["username"], ticket["notes"]) == \
        ("pending", "critical", "sam", "VIP")
    history = client.get(f"{URL}/T-102/activity", headers=agent).json()
    entries = {(a["action"], a["field"], a["old_value"], a["new_value"]) for a in history}
    assert ("status_changed", "status", "new", "pending") in entries
    assert ("priority_changed", "priority", "medium", "critical") in entries
    assert ("assigned", "assignee_id", None, "sam") in entries
    assert ("updated", "notes", None, None) in entries
    assert all(a["actor"]["username"] == "cleo" for a in history if a["action"] != "seeded")
    before = len(history)
    client.patch(f"{URL}/T-102", headers=agent, json={"status": "pending"})          # no real change
    assert len(client.get(f"{URL}/T-102/activity", headers=agent).json()) == before


def test_requester_may_edit_only_their_four_fields(client, as_user):
    ticket = create(client, as_user("uma"))
    url = f"{URL}/{ticket['ticket_id']}"
    assert client.patch(url, headers=as_user("uma"), json={"title": "Printer smoking", "priority": "low"}).status_code == 200
    r = client.patch(url, headers=as_user("uma"), json={"status": "resolved"})
    assert r.status_code == 403 and "status" in r.json()["error"]["message"]
    assert client.patch(url, headers=as_user("vera"), json={"title": "Viewer edit"}).status_code == 403
    client.patch(url, headers=as_user("cleo"), json={"status": "closed"})
    assert client.patch(url, headers=as_user("uma"), json={"title": "Too late"}).status_code == 403


def test_patch_rules(client, as_user):
    agent = as_user("cleo")
    assert client.patch(f"{URL}/T-101", headers=agent, json={}).status_code == 400
    assert client.patch(f"{URL}/T-101", headers=agent, json={"title": None}).status_code == 422
    assert client.patch(f"{URL}/T-101", headers=agent, json={"status": "lost"}).status_code == 422
    assert client.patch(f"{URL}/T-999", headers=agent, json={"title": "Missing"}).status_code == 404
    cleared = client.patch(f"{URL}/T-101", headers=agent, json={"category_id": None, "assignee_id": None}).json()
    assert cleared["category"] is None and cleared["assignee"] is None


def test_assignment_rules(client, as_user, user_id):
    agent = as_user("cleo")
    r = client.post(f"{URL}/T-103/assign", headers=agent, json={"assignee_id": user_id("sam")})
    assert r.status_code == 200 and r.json()["assignee"]["username"] == "sam"
    assert client.post(f"{URL}/T-103/assign", headers=agent, json={"assignee_id": user_id("uma")}).status_code == 400
    assert client.post(f"{URL}/T-103/assign", headers=agent, json={"assignee_id": 9999}).status_code == 400
    assert client.post(f"{URL}/T-103/assign", headers=as_user("vera"), json={"assignee_id": user_id("sam")}).status_code == 403
    r = client.post(f"{URL}/T-103/assign", headers=agent, json={"assignee_id": None})
    assert r.json()["assignee"] is None
    actions = [a["action"] for a in client.get(f"{URL}/T-103/activity", headers=agent).json()]
    assert actions[:2] == ["unassigned", "assigned"]


def test_inactive_category_cannot_be_used(client, as_user):
    admin = as_user("admin")
    category = client.post("/api/v2/categories", headers=admin, json={"name": "Old stuff"}).json()
    client.patch(f"/api/v2/categories/{category['category_id']}", headers=admin, json={"is_active": False})
    r = client.post(URL, headers=as_user("uma"), json={"title": "Old thing", "category_id": category["category_id"]})
    assert r.status_code == 400


def test_only_admins_delete_and_history_survives(client, as_user):
    ticket = create(client, as_user("uma"))
    url = f"{URL}/{ticket['ticket_id']}"
    client.post(f"{url}/comments", headers=as_user("uma"), json={"body": "Still burning"})
    assert client.delete(url, headers=as_user("cleo")).status_code == 403
    assert client.delete(url, headers=as_user("uma")).status_code == 403
    assert client.delete(url, headers=as_user("admin")).status_code == 204
    assert client.get(url, headers=as_user("admin")).status_code == 404
    assert client.delete(url, headers=as_user("admin")).status_code == 404
    history = client.get("/api/v2/activity", headers=as_user("admin"), params={"ticket_id": ticket["ticket_id"]}).json()
    assert [a["action"] for a in history["items"]][0] == "deleted"
    assert create(client, as_user("uma"))["ticket_id"] != ticket["ticket_id"]     # IDs are never reused


def test_internal_notes_are_hidden_from_requesters(client, as_user):
    ticket_id = create(client, as_user("uma"), title="Laptop fan noise")["ticket_id"]
    client.patch(f"/api/v2/tickets/{ticket_id}", headers=as_user("cleo"), json={"notes": "replace under warranty"})
    assert client.get(f"/api/v2/tickets/{ticket_id}", headers=as_user("cleo")).json()["notes"] == "replace under warranty"
    assert client.get(f"/api/v2/tickets/{ticket_id}", headers=as_user("uma")).json()["notes"] is None
    listed = client.get("/api/v2/tickets", headers=as_user("uma"), params={"q": ticket_id}).json()["items"]
    assert [t["notes"] for t in listed] == [None]


def test_comment_text_stays_out_of_the_history(client, as_user):
    ticket_id = create(client, as_user("uma"), title="VPN drops")["ticket_id"]
    client.post(f"/api/v2/tickets/{ticket_id}/comments", headers=as_user("uma"), json={"body": "secret-ish text"})
    history = client.get(f"/api/v2/tickets/{ticket_id}/activity", headers=as_user("cleo")).json()
    assert [(a["action"], a["new_value"]) for a in history if a["action"] == "commented"] == [("commented", None)]
