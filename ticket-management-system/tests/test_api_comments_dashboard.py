"""Comments, dashboards and the activity monitor."""
from collections import Counter

from sqlalchemy import select

from app.schema import tickets


def test_conversation_in_order_with_authors(client, as_user):
    url = "/api/v2/tickets/T-104/comments"
    first = client.post(url, headers=as_user("cleo"), json={"body": "  On it.  "})
    assert first.status_code == 201 and first.json()["body"] == "On it."
    client.post(url, headers=as_user("sam"), json={"body": "Fixed the cable."})
    bodies = [(c["author"]["username"], c["body"]) for c in client.get(url, headers=as_user("vera")).json()]
    assert bodies[-2:] == [("cleo", "On it."), ("sam", "Fixed the cable.")]
    assert client.get("/api/v2/tickets/T-104", headers=as_user("vera")).json()["comment_count"] == len(bodies)


def test_who_may_comment(client, as_user):
    own = client.post("/api/v2/tickets", headers=as_user("uma"), json={"title": "Mouse broken"}).json()["ticket_id"]
    assert client.post(f"/api/v2/tickets/{own}/comments", headers=as_user("uma"), json={"body": "Any news?"}).status_code == 201
    assert client.post("/api/v2/tickets/T-102/comments", headers=as_user("uma"), json={"body": "Hi"}).status_code == 404
    assert client.post("/api/v2/tickets/T-102/comments", headers=as_user("vera"), json={"body": "Hi"}).status_code == 403
    assert client.post("/api/v2/tickets/T-102/comments", headers=as_user("cleo"), json={"body": "   "}).status_code == 422
    assert client.post("/api/v2/tickets/T-102/comments", headers=as_user("cleo"),
                       json={"body": "x" * 5001}).status_code == 422


def test_dashboard_counts_match_the_database(client, as_user, engine):
    with engine.connect() as conn:
        rows = conn.execute(select(tickets.c.status, tickets.c.priority, tickets.c.assignee_id)).all()
    statuses = Counter(r.status for r in rows)
    data = client.get("/api/v2/dashboard", headers=as_user("cleo")).json()
    assert data["scope"] == "all"
    assert data["counts"]["total"] == len(rows) == 30
    assert data["by_status"] == {s: statuses.get(s, 0) for s in ("new", "in_progress", "pending", "resolved", "closed")}
    assert sum(data["by_priority"].values()) == 30
    open_rows = [r for r in rows if r.status in ("new", "in_progress", "pending")]
    assert data["counts"]["open"] == len(open_rows)
    assert data["counts"]["high_priority_open"] == sum(r.priority in ("high", "critical") for r in open_rows)
    assert data["counts"]["unassigned_open"] == sum(r.assignee_id is None for r in open_rows)
    assert len(data["recent_activity"]) == 9      # the 10 newest in the range, less the sample history's "seeded" marker


def test_dashboard_filters_narrow_every_figure(client, as_user, engine):
    with engine.connect() as conn:
        rows = conn.execute(select(tickets.c.ticket_id, tickets.c.title, tickets.c.status, tickets.c.priority,
                                   tickets.c.assignee_id)).all()
    picked = [r for r in rows if r.priority == "high"]
    data = client.get("/api/v2/dashboard", headers=as_user("cleo"), params={"priority": "high"}).json()
    assert (data["filters"]["status"], data["filters"]["priority"], data["filters"]["range"]) == (None, "high", "all")
    assert data["counts"]["total"] == len(picked) and set(data["by_priority"].values()) <= {0, len(picked)}
    assert data["by_status"] == {s: sum(r.status == s for r in picked)
                                 for s in ("new", "in_progress", "pending", "resolved", "closed")}
    both = client.get("/api/v2/dashboard", headers=as_user("cleo"), params={"priority": "high", "status": "new"}).json()
    assert both["counts"]["total"] == sum(r.status == "new" for r in picked)
    by_id = {r.ticket_id: r for r in rows}
    assert {a["ticket_id"] for a in data["recent_activity"]} <= {r.ticket_id for r in picked}
    for ticket_id, shown in data["tickets"].items():
        assert (shown["title"], shown["status"], shown["priority"]) == (
            by_id[ticket_id].title, by_id[ticket_id].status, by_id[ticket_id].priority)
    assert client.get("/api/v2/dashboard", headers=as_user("cleo"), params={"status": "open"}).status_code == 422


def test_requester_dashboard_covers_only_their_tickets(client, as_user):
    data = client.get("/api/v2/dashboard", headers=as_user("uma")).json()
    assert data["scope"] == "mine" and data["counts"]["total"] == 6
    mine = {t["ticket_id"] for t in client.get("/api/v2/tickets", headers=as_user("uma"), params={"limit": 100}).json()["items"]}
    assert {a["ticket_id"] for a in data["recent_activity"]} <= mine


def test_dashboard_reflects_a_change(client, as_user):
    before = client.get("/api/v2/dashboard", headers=as_user("cleo")).json()
    client.patch("/api/v2/tickets/T-101", headers=as_user("cleo"), json={"status": "closed"})
    after = client.get("/api/v2/dashboard", headers=as_user("cleo")).json()
    assert after["by_status"]["closed"] == before["by_status"]["closed"] + 1
    assert after["recent_activity"][0]["action"] == "status_changed"


def test_admin_overview_and_activity_monitor(client, as_user):
    overview = client.get("/api/v2/admin/overview", headers=as_user("admin")).json()
    assert overview["users"]["by_role"] == {"user": 1, "viewer": 1, "clerk": 2, "admin": 1}
    assert {w["username"] for w in overview["workload"]} == {"admin", "cleo", "sam"}
    assert sum(c["n"] for c in overview["by_category"]) == 30
    assert client.get("/api/v2/admin/overview", headers=as_user("cleo")).status_code == 403

    feed = client.get("/api/v2/activity", headers=as_user("admin"), params={"action": "commented", "limit": 5}).json()
    assert feed["total"] == 9 and len(feed["items"]) == 5 and feed["next_offset"] == 5
    assert {a["action"] for a in feed["items"]} == {"commented"}
    assert client.get("/api/v2/activity", headers=as_user("cleo")).status_code == 403
