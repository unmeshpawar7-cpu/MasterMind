"""The dashboard fixes: each count matches the list it opens, no future opened dates, "unresolved" versus
"Open", filtered shares, exact resolve times, and every resolved or closed ticket counted.

The wording, chips and links themselves are checked in a browser by e2e/test_dashboard.py."""
from datetime import date, timedelta

import pytest
from sqlalchemy import func, select, update

from app.api.security import as_utc
from app.schema import ticket_activity, tickets
from app.seed import fix_future_opened_dates

TICKETS, DASHBOARD, ANALYTICS = "/api/v2/tickets", "/api/v2/dashboard", "/api/v2/dashboard/analytics"
FILTERS = [{}, {"status": "new"}, {"status": "in_progress"}, {"priority": "high"}, {"priority": "critical"},
           {"priority": "low"}, {"status": "resolved", "priority": "high"}]
UNRESOLVED = ("new", "in_progress", "pending")


def listed(client, headers, **params) -> int:
    """How many tickets the ticket list shows for these parameters."""
    r = client.get(TICKETS, headers=headers, params={**params, "limit": 1})
    assert r.status_code == 200, r.text
    return r.json()["total"]


# ---------------------------------------------------------------- 1. counts and the lists they open

def test_ticket_list_takes_several_priorities_separated_by_commas(client, as_user):
    agent = as_user("cleo")
    both = client.get(TICKETS, headers=agent, params={"priority": "high,critical", "limit": 100}).json()
    assert both["total"] > 0 and {t["priority"] for t in both["items"]} <= {"high", "critical"}
    assert both["total"] == listed(client, agent, priority="high") + listed(client, agent, priority="critical")
    one = client.get(TICKETS, headers=agent, params={"priority": "high", "limit": 100}).json()
    assert {t["priority"] for t in one["items"]} == {"high"}                     # one value still works
    for bad in ("high,urgent", "high,", ",high", "HIGH", "high critical"):
        assert client.get(TICKETS, headers=agent, params={"priority": bad}).status_code == 422, bad


def test_high_priority_card_no_longer_counts_less_than_its_list(client, as_user):
    """The bug: the card counted high and critical tickets but linked to every unresolved ticket."""
    agent = as_user("cleo")
    counts = client.get(DASHBOARD, headers=agent).json()["counts"]
    assert listed(client, agent, open_only=True) > counts["high_priority_open"]          # the old link
    assert listed(client, agent, open_only=True, priority="high,critical") == counts["high_priority_open"]


@pytest.mark.parametrize("username", ["cleo", "vera", "uma"])
def test_every_card_and_bar_count_matches_the_list_it_links_to(client, as_user, username):
    """The same links dashboard.js builds, for a support agent, a viewer and a requester, with and without filters."""
    headers = as_user(username)
    for chosen in FILTERS:
        data = client.get(DASHBOARD, headers=headers, params=chosen).json()
        counts = data["counts"]
        assert listed(client, headers, **chosen) == counts["total"], chosen
        for status, n in data["by_status"].items():          # status cards and bars
            if chosen.get("status", status) == status:
                assert listed(client, headers, **{**chosen, "status": status}) == n, (chosen, status)
            else:
                assert n == 0                                  # ruled out by the filter, so not linked
        for priority, n in data["by_priority"].items():      # priority bars
            if chosen.get("priority", priority) == priority:
                assert listed(client, headers, **{**chosen, "priority": priority}) == n, (chosen, priority)
            else:
                assert n == 0
        high = [p for p in ("high", "critical") if chosen.get("priority", p) == p]
        if high:
            assert listed(client, headers, **{**chosen, "priority": ",".join(high), "open_only": True}) \
                == counts["high_priority_open"], chosen
        else:
            assert counts["high_priority_open"] == 0
        if username == "cleo":
            assert listed(client, headers, **chosen, assignee="me", open_only=True) == counts["assigned_to_me"]
        else:
            assert listed(client, headers, **chosen, assignee="none", open_only=True) == counts["unassigned_open"]


# ---------------------------------------------------------------- 2. opened dates

def days_from_today(n: int) -> str:
    return (date.today() + timedelta(days=n)).isoformat()


def test_the_app_refuses_an_opened_date_in_the_future(client, as_user):
    agent = as_user("cleo")
    refused = client.post(TICKETS, headers=agent, json={"title": "Printer jams", "opened_on": days_from_today(1)})
    assert refused.status_code == 422 and "future" in refused.text
    made = client.post(TICKETS, headers=agent, json={"title": "Printer jams", "opened_on": days_from_today(0)})
    assert made.status_code == 201
    path = f"{TICKETS}/{made.json()['ticket_id']}"
    assert client.patch(path, headers=agent, json={"opened_on": days_from_today(30)}).status_code == 422
    assert client.patch(path, headers=agent, json={"opened_on": days_from_today(-3)}).json()["opened_on"] \
        == days_from_today(-3)


def test_seed_moves_a_future_opened_date_to_the_day_the_ticket_was_recorded(engine, client, as_user):
    today = date.today()
    later = today + timedelta(days=5)
    with engine.begin() as conn:
        conn.execute(update(tickets).where(tickets.c.ticket_id == "T-108").values(opened_on=later))
        created = conn.execute(select(tickets.c.created_at).where(tickets.c.ticket_id == "T-108")).scalar_one()
        fixed = fix_future_opened_dates(conn, today)
        again = fix_future_opened_dates(conn, today)
        opened = conn.execute(select(tickets.c.opened_on).where(tickets.c.ticket_id == "T-108")).scalar_one()
    expected = min(as_utc(created).date(), today)
    assert fixed == [("T-108", later, expected)] and opened == expected and again == []
    latest = client.get(f"{TICKETS}/T-108/activity", headers=as_user("cleo")).json()[0]
    assert (latest["action"], latest["field"], latest["old_value"], latest["new_value"]) \
        == ("seeded", "opened_on", later.isoformat(), expected.isoformat())


def test_after_the_seed_no_ticket_opens_in_the_future(engine, client, as_user):
    with engine.connect() as conn:
        future = conn.execute(select(func.count()).select_from(tickets)
                              .where(tickets.c.opened_on > date.today())).scalar_one()
    assert future == 0
    ages = client.get(ANALYTICS, headers=as_user("cleo")).json()["backlog_age"]
    assert [a["label"] for a in ages] == ["0-2 days", "3-7 days", "8-30 days", "Over 30 days"]


def test_a_future_date_from_the_course_api_or_pipeline_still_gets_its_own_bucket(engine, client, as_user):
    with engine.begin() as conn:
        conn.execute(update(tickets).where(tickets.c.ticket_id == "T-102")
                     .values(opened_on=date.today() + timedelta(days=9), status="new"))
    ages = {a["label"]: a["value"] for a in client.get(ANALYTICS, headers=as_user("cleo")).json()["backlog_age"]}
    assert ages["Opened date in the future"] == 1


# ---------------------------------------------------------------- 3. "unresolved" is not "Open"

def test_unresolved_count_covers_open_in_progress_and_pending(client, as_user):
    data = client.get(DASHBOARD, headers=as_user("cleo")).json()
    s = data["by_status"]
    assert data["counts"]["open"] == sum(s[k] for k in UNRESOLVED) > s["new"]     # the Open card shows s["new"]


# ---------------------------------------------------------------- 5. resolve times keep their minutes

def test_a_two_minute_fix_is_reported_in_seconds_not_as_zero_hours(engine, client, as_user):
    agent = as_user("cleo")
    ticket_id = client.post(TICKETS, headers=agent, json={"title": "Password reset"}).json()["ticket_id"]
    client.patch(f"{TICKETS}/{ticket_id}", headers=agent, json={"status": "resolved"})
    with engine.begin() as conn:
        done_at = conn.execute(select(ticket_activity.c.created_at).where(
            ticket_activity.c.ticket_id == ticket_id, ticket_activity.c.new_value == "resolved")).scalar_one()
        conn.execute(update(tickets).where(tickets.c.ticket_id == ticket_id)
                     .values(created_at=as_utc(done_at) - timedelta(minutes=2)))
    r = client.get(ANALYTICS, headers=agent).json()["resolution"]
    assert r["resolved_tickets"] == 1 and r["average_hours"] == 0.0                # what the card used to show
    assert r["average_seconds"] == r["median_seconds"] == 120


# ---------------------------------------------------------------- 6. every resolved or closed ticket counts

def test_resolved_or_closed_counts_imported_tickets_and_says_which_have_no_history(client, as_user):
    agent, uma = as_user("cleo"), as_user("uma")
    imported = client.get(DASHBOARD, headers=agent).json()["by_status"]
    ticket_id = client.post(TICKETS, headers=uma, json={"title": "VPN drops"}).json()["ticket_id"]
    client.patch(f"{TICKETS}/{ticket_id}", headers=agent, json={"status": "closed"})

    now = client.get(DASHBOARD, headers=agent).json()["by_status"]
    r = client.get(ANALYTICS, headers=agent).json()["resolution"]
    assert r["done_tickets"] == now["resolved"] + now["closed"] == imported["resolved"] + imported["closed"] + 1
    assert r["done_without_history"] == imported["resolved"] + imported["closed"]     # course data: no history
    assert r["resolved_tickets"] == 1

    assert client.get(ANALYTICS, headers=agent, params={"status": "new"}).json()["resolution"]["done_tickets"] == 0
    own = client.get(DASHBOARD, headers=uma).json()["by_status"]
    mine = client.get(ANALYTICS, headers=uma).json()["resolution"]
    assert mine["done_tickets"] == own["resolved"] + own["closed"]


# ---------------------------------------------------------------- the dashboard review: weekly charts, quieter activity

def test_periods_past_two_weeks_chart_by_week_and_the_backlog_follows(client, as_user):
    agent = as_user("cleo")
    week = client.get(ANALYTICS, headers=agent, params={"range": "7d"}).json()
    assert week["period"]["unit"] == "day" and len(week["flow"]) == 7
    assert [p["day"] for p in week["backlog_trend"]] == [f["end"] for f in week["flow"]]
    month = client.get(ANALYTICS, headers=agent, params={"range": "30d"}).json()
    flow = month["flow"]
    assert month["period"]["unit"] == "week" and 5 <= len(flow) <= 6
    assert flow[0]["start"] == month["period"]["from"] and flow[-1]["end"] == month["period"]["to"]
    assert all(date.fromisoformat(f["start"]).weekday() == 0 for f in flow[1:])          # Monday to Sunday weeks
    assert [p["day"] for p in month["backlog_trend"]] == [f["end"] for f in flow]
    total = client.get(DASHBOARD, headers=agent, params={"range": "30d"}).json()["counts"]["total"]
    assert sum(f["created"]["value"] for f in flow) == total


def test_recent_activity_leaves_out_the_systems_data_clean_ups(engine, client, as_user):
    agent = as_user("cleo")
    with engine.begin() as conn:
        conn.execute(update(tickets).where(tickets.c.ticket_id == "T-108").values(opened_on=date.today() + timedelta(days=5)))
        assert fix_future_opened_dates(conn, date.today())
    assert client.get(f"{TICKETS}/T-108/activity", headers=agent).json()[0]["action"] == "seeded"   # kept in its history
    with engine.connect() as conn:
        others = conn.execute(select(func.count()).select_from(ticket_activity)
                              .where(ticket_activity.c.action != "seeded")).scalar_one()
    recent = client.get(DASHBOARD, headers=agent, params={"range": "all"}).json()["recent_activity"]
    assert len(recent) == min(10, others) and all(a["action"] != "seeded" for a in recent)
