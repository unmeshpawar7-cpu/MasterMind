"""The upgraded dashboard: SLA targets and states, the date range, trends and sparklines, my work, the new charts,
and the rule behind all of them: every number the two dashboard calls return comes with the ticket-list query
that shows exactly those tickets.

The page itself (two calls, links, refresh, night mode, phones) is checked in a browser by e2e/test_dashboard.py."""
import statistics
import time
from datetime import date, datetime, timedelta, timezone

import pytest

from app.api import sla
from app.api.ticket_facts import local_day, merge
from app.sample_history import add_sample_history
from app.schema import sla_targets

TICKETS, DASHBOARD, ANALYTICS, TARGETS = "/api/v2/tickets", "/api/v2/dashboard", "/api/v2/dashboard/analytics", "/api/v2/sla-targets"
NOW = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
TODAY = local_day(datetime.now(timezone.utc))


def listed(client, headers, query: dict) -> int:
    r = client.get(TICKETS, headers=headers, params={**query, "limit": 1})
    assert r.status_code == 200, (query, r.text)
    return r.json()["total"]


def numbers(node, path=""):
    """Every (where, value, query) in a dashboard response: each {value, query}, and each KPI's previous period."""
    if isinstance(node, dict):
        if isinstance(node.get("value"), int) and "query" in node:
            yield path, node["value"], node["query"]
        if node.get("previous") is not None:       # None: "all time" has no earlier period
            yield f"{path}.previous", node["previous"], node["previous_query"]
        for key, child in node.items():
            if key not in ("query", "previous_query"):
                yield from numbers(child, f"{path}.{key}")
    elif isinstance(node, list):
        for i, child in enumerate(node):
            yield from numbers(child, f"{path}[{i}]")


@pytest.fixture
def history(engine):
    """About 200 tickets over the last 90 days, with assignments, replies, resolutions and closures."""
    with engine.begin() as conn:
        added = add_sample_history(conn)
    assert added > 150
    return engine


# ---------------------------------------------------------------- SLA states

@pytest.mark.parametrize(("hours_ago", "status", "expected"), [
    (0, "new", "on_track"),
    (3.2, "new", "on_track"),            # exactly 80% used, 20% left: not yet at risk
    (3.21, "in_progress", "at_risk"),    # less than 20% left
    (3.99, "pending", "at_risk"),        # the clock runs while a ticket waits too
    (4, "new", "breached"),              # the whole target used
    (30, "in_progress", "breached"),
    (30, "resolved", None),              # resolved and closed tickets have no SLA state
    (30, "closed", None),
])
def test_sla_state_boundaries_for_a_four_hour_target(hours_ago, status, expected):
    created = NOW - timedelta(hours=hours_ago)
    assert sla.state(status, "critical", created, NOW, sla.DEFAULT_TARGET_HOURS) == expected


def test_sla_targets_default_per_priority_and_can_be_changed(engine):
    assert sla.DEFAULT_TARGET_HOURS == {"critical": 4.0, "high": 8.0, "medium": 24.0, "low": 72.0}
    with engine.begin() as conn:
        assert sla.load_targets(conn) == sla.DEFAULT_TARGET_HOURS
        conn.execute(sla_targets.delete())                        # a missing row falls back to its default
        assert sla.load_targets(conn) == sla.DEFAULT_TARGET_HOURS
        assert sla.save_targets(conn, {"high": 6.5})["high"] == 6.5    # inserted
        assert sla.save_targets(conn, {"high": 7})["high"] == 7.0       # updated
        assert sla.load_targets(conn) == {**sla.DEFAULT_TARGET_HOURS, "high": 7.0}


def test_only_admins_edit_sla_targets_and_values_are_checked(client, as_user):
    assert client.get(TARGETS, headers=as_user("uma")).json() == sla.DEFAULT_TARGET_HOURS     # anyone signed in reads them
    assert client.get(TARGETS).status_code == 401
    assert client.put(TARGETS, headers=as_user("cleo"), json={"critical": 2}).status_code == 403
    admin = as_user("admin")
    for bad in ({"critical": 0}, {"critical": -1}, {"low": 9000}, {"high": "soon"}, {"urgent": 2}):
        assert client.put(TARGETS, headers=admin, json=bad).status_code == 422, bad
    assert client.put(TARGETS, headers=admin, json={}).status_code == 400
    r = client.put(TARGETS, headers=admin, json={"critical": 2, "low": 48})
    assert r.status_code == 200 and r.json() == {**sla.DEFAULT_TARGET_HOURS, "critical": 2.0, "low": 48.0}
    assert client.get(DASHBOARD, headers=admin).json()["sla"]["targets"]["critical"] == 2.0


def test_sla_counts_follow_the_targets(client, as_user, history):
    """Every unresolved ticket is in exactly one state; a year-long target puts them all on track."""
    agent, admin = as_user("cleo"), as_user("admin")
    before = client.get(DASHBOARD, headers=agent, params={"range": "90d"}).json()
    states = {s["key"]: s["value"] for s in before["sla"]["states"]}
    unresolved = listed(client, agent, before["kpis"][0]["query"] | {"open_only": "true"})
    assert sum(states.values()) == unresolved and set(states) == {"breached", "at_risk", "on_track"} and states["breached"] > 0
    r = client.put(TARGETS, headers=admin, json={p: 8760 for p in sla.DEFAULT_TARGET_HOURS})
    assert r.status_code == 200, r.text
    after = {s["key"]: s["value"] for s in client.get(DASHBOARD, headers=agent, params={"range": "90d"}).json()["sla"]["states"]}
    assert after == {"breached": 0, "at_risk": 0, "on_track": unresolved}


def test_sla_targets_are_stored_to_a_tenth_of_an_hour(client, as_user):
    admin = as_user("admin")
    assert client.put(TARGETS, headers=admin, json={"critical": 0.05}).status_code == 422      # would be stored as 0
    assert client.put(TARGETS, headers=admin, json={"critical": 2.25, "high": 0.1}).json() | {} == {
        **sla.DEFAULT_TARGET_HOURS, "critical": 2.2, "high": 0.1}
    assert client.get(TARGETS, headers=admin).json()["critical"] == 2.2


# ---------------------------------------------------------------- the one rule: a number equals its list

@pytest.mark.parametrize("username", ["cleo", "vera", "uma"])
@pytest.mark.parametrize("params", [{}, {"range": "7d", "priority": "high,critical"},
                                    {"range": "90d", "status": "in_progress", "category_id": "none"}])
def test_every_dashboard_number_equals_the_list_its_query_opens(client, as_user, history, username, params):
    headers = as_user(username)
    expected: dict[tuple, set] = {}
    for url in (DASHBOARD, ANALYTICS):
        r = client.get(url, headers=headers, params=params)
        assert r.status_code == 200, r.text
        for where, value, query in numbers(r.json()):
            if query is None:
                assert value == 0, where                  # the filters contradict: nothing to list
                continue
            expected.setdefault(tuple(sorted(query.items())), set()).add((where, value))
    assert len(expected) > 40
    for query, seen in expected.items():
        total = listed(client, headers, dict(query))
        assert {value for _, value in seen} == {total}, (dict(query), sorted(seen)[:3], total)


def test_the_counts_cover_the_chosen_period_and_compare_with_the_one_before(client, as_user, history):
    agent = as_user("cleo")
    data = client.get(DASHBOARD, headers=agent, params={"range": "30d"}).json()
    period = data["period"]
    assert (period["from"], period["to"], period["days"]) == ((TODAY - timedelta(days=29)).isoformat(), TODAY.isoformat(), 30)
    assert period["previous_to"] == (TODAY - timedelta(days=30)).isoformat() and period["unit"] == "week"
    total = data["kpis"][0]
    assert total["key"] == "total" and total["query"] == {"created_from": period["from"], "created_to": period["to"]}
    assert total["previous_query"] == {"created_from": period["previous_from"], "created_to": period["previous_to"]}
    assert [p["day"] for p in total["spark"]] == [(TODAY - timedelta(days=n)).isoformat() for n in range(6, -1, -1)]
    assert sum(p["value"] for p in total["spark"]) == listed(client, agent, {"created_from": total["spark"][0]["day"]})
    whole = client.get(DASHBOARD, headers=agent, params={"range": "all"}).json()
    assert whole["counts"]["total"] == listed(client, agent, {}) > total["value"]
    assert whole["kpis"][0]["previous"] is None and whole["period"]["previous_from"] is None


def test_filters_narrow_the_numbers_but_not_my_work(client, as_user, history):
    agent = as_user("cleo")
    plain = client.get(DASHBOARD, headers=agent, params={"range": "90d"}).json()
    narrow = client.get(DASHBOARD, headers=agent, params={"range": "90d", "priority": "low", "assignee": "none"}).json()
    assert narrow["counts"]["total"] < plain["counts"]["total"]
    assert narrow["filters"] | {} == {**narrow["filters"], "priority": "low", "assignee": "none", "range": "90d"}
    assert narrow["my_work"] == plain["my_work"]                       # my work is about me, whatever the filters
    assert [i["key"] for i in plain["my_work"]["items"]] == ["assigned", "overdue", "waiting_on_me"]
    requester = client.get(DASHBOARD, headers=as_user("uma")).json()["my_work"]
    assert requester["role"] == "reporter" and [i["key"] for i in requester["items"]] == ["reported", "overdue", "waiting_on_me"]


@pytest.mark.parametrize(("params", "problem"), [
    ({"range": "custom", "from": "2026-12-01"}, "both"),
    ({"range": "custom", "from": "2026-12-10", "to": "2026-12-01"}, "on or before"),
    ({"range": "custom", "from": "2020-01-01", "to": "2026-12-01"}, "at most 731 days"),
    ({"range": "custom", "from": TODAY.isoformat(), "to": (TODAY + timedelta(days=1)).isoformat()}, "after today"),
])
def test_custom_ranges_are_checked(client, as_user, params, problem):
    r = client.get(DASHBOARD, headers=as_user("cleo"), params=params)
    assert r.status_code == 422 and problem in r.text
    assert client.get(ANALYTICS, headers=as_user("cleo"), params=params).status_code == 422


def test_unknown_ranges_and_list_filters_are_refused(client, as_user):
    agent = as_user("cleo")
    assert client.get(DASHBOARD, headers=agent, params={"range": "1y"}).status_code == 422
    for bad in ({"sla": "late"}, {"first_response": "soon"}, {"backlog_on": "yesterday"}, {"customer_id": "acme"},
                {"created_from": "21/12/2026"}, {"status": "new,open"}, {"category_id": "misc"}):
        assert client.get(TICKETS, headers=agent, params=bad).status_code == 422, bad


def test_a_custom_range_counts_exactly_its_days(client, as_user, history):
    agent = as_user("cleo")
    start, end = TODAY - timedelta(days=20), TODAY - timedelta(days=10)
    data = client.get(DASHBOARD, headers=agent, params={"range": "custom", "from": start.isoformat(), "to": end.isoformat()}).json()
    assert data["period"]["days"] == 11 and data["period"]["previous_to"] == (start - timedelta(days=1)).isoformat()
    assert data["counts"]["total"] == listed(client, agent, {"created_from": start.isoformat(), "created_to": end.isoformat()})


# ---------------------------------------------------------------- the history-based list filters

def new_ticket(client, headers, **body) -> str:
    r = client.post(TICKETS, headers=headers, json={"title": "Scanner jams", **body})
    assert r.status_code == 201, r.text
    return r.json()["ticket_id"]


def ids(client, headers, **query) -> set[str]:
    return {t["ticket_id"] for t in client.get(TICKETS, headers=headers, params={**query, "limit": 100}).json()["items"]}


def test_backlog_resolution_and_first_response_filters(client, as_user, user_id):
    uma, cleo = as_user("uma"), as_user("cleo")
    today, yesterday = TODAY.isoformat(), (TODAY - timedelta(days=1)).isoformat()
    ticket = new_ticket(client, uma)
    assert ticket in ids(client, cleo, backlog_on=today) and ticket not in ids(client, cleo, backlog_on=yesterday)
    assert ticket in ids(client, cleo, first_response="none")
    client.post(f"{TICKETS}/{ticket}/comments", headers=uma, json={"body": "Still jammed"})      # the requester's own words
    assert ticket in ids(client, cleo, first_response="none")
    client.post(f"{TICKETS}/{ticket}/comments", headers=cleo, json={"body": "Looking now"})
    assert ticket in ids(client, cleo, first_response="under_1h")
    assert ticket not in ids(client, cleo, resolved_from=today)
    client.patch(f"{TICKETS}/{ticket}", headers=cleo, json={"status": "resolved"})
    assert ticket in ids(client, cleo, resolved_from=today, resolved_to=today, resolved_in_app="true")
    assert ticket not in ids(client, cleo, backlog_on=today)
    assert "T-101" not in ids(client, cleo, resolved_in_app="true")       # course tickets arrive already done


def test_waiting_on_me_for_agents_and_requesters(client, as_user, user_id):
    uma, cleo = as_user("uma"), as_user("cleo")
    ticket = new_ticket(client, uma)
    client.patch(f"{TICKETS}/{ticket}", headers=cleo, json={"assignee_id": user_id("cleo")})
    assert ticket in ids(client, cleo, waiting_on_me="true")              # assigned, nobody has answered yet
    client.post(f"{TICKETS}/{ticket}/comments", headers=cleo, json={"body": "Which floor?"})
    assert ticket not in ids(client, cleo, waiting_on_me="true")          # the agent wrote last
    client.post(f"{TICKETS}/{ticket}/comments", headers=uma, json={"body": "Third"})
    assert ticket in ids(client, cleo, waiting_on_me="true")              # the requester answered
    assert ticket not in ids(client, uma, waiting_on_me="true")
    client.patch(f"{TICKETS}/{ticket}", headers=cleo, json={"status": "pending"})
    assert ticket in ids(client, uma, waiting_on_me="true")               # pending: waiting for the requester
    assert ticket not in ids(client, cleo, waiting_on_me="true")
    item = {i["key"]: i for i in client.get(DASHBOARD, headers=uma).json()["my_work"]["items"]}["waiting_on_me"]
    assert item["value"] == listed(client, uma, item["query"]) >= 1


# ---------------------------------------------------------------- combining filters

def test_merge_combines_or_refuses_two_conditions():
    assert merge({"status": "new"}, {"status": "new"}, 7) == ({"status": "new"}, {})
    assert merge({}, {"status": "new"}, 7) == ({"status": "new"}, {"status": "new"})
    assert merge({"priority": "critical,high"}, {"priority": "high,low"}, 7) == ({"priority": "high"}, {"priority": "high"})
    assert merge({"status": "resolved,closed"}, {"status": "closed,resolved"}, 7)[0] == {"status": "resolved,closed"}
    assert merge({"status": "new"}, {"status": "closed"}, 7) == (None, {})
    assert merge({"assignee": "me"}, {"assignee": "7"}, 7)[0] == {"assignee": "7"}           # me is user 7
    assert merge({"assignee": "me"}, {"assignee": "8"}, 7) == (None, {})
    assert merge({"assignee": "none"}, {"assignee": "me"}, 7) == (None, {})
    days = merge({"created_from": "2026-12-01", "created_to": "2026-12-31"}, {"created_from": "2026-12-10", "created_to": "2026-12-20"}, 7)
    assert days[0] == {"created_from": "2026-12-10", "created_to": "2026-12-20"}
    assert merge({"created_from": "2026-12-10"}, {"created_to": "2026-12-01"}, 7) == (None, {})
    assert merge({"sla": "breached"}, {"sla": "on_track"}, 7) == (None, {})


def test_contradicting_filters_give_zero_without_a_link(client, as_user):
    agent = as_user("cleo")
    data = client.get(DASHBOARD, headers=agent, params={"status": "closed"}).json()
    kpi = {k["key"]: k for k in data["kpis"]}
    assert kpi["new"] == kpi["new"] | {"value": 0, "query": None}
    for state in data["sla"]["states"]:            # closed tickets have no SLA state: 0, and the list it opens is empty
        assert state["value"] == 0 and listed(client, agent, state["query"]) == 0


# ---------------------------------------------------------------- the two calls are quick

@pytest.mark.parametrize("url", [DASHBOARD, ANALYTICS])
def test_each_dashboard_call_answers_within_200_ms_on_sample_data(client, as_user, history, url):
    headers = as_user("cleo")
    client.get(url, headers=headers, params={"range": "90d"})             # warm up
    timings = []
    for _ in range(5):
        start = time.perf_counter()
        assert client.get(url, headers=headers, params={"range": "90d"}).status_code == 200
        timings.append(time.perf_counter() - start)
    assert statistics.median(timings) < 0.2, timings


def test_sample_history_is_realistic_and_runs_once(client, as_user, history):
    agent = as_user("cleo")
    everything = client.get(TICKETS, headers=agent, params={"limit": 1}).json()["total"]
    assert 190 <= everything <= 210
    for status in ("new", "in_progress", "pending", "resolved", "closed"):
        assert listed(client, agent, {"status": status}) > 0, status
    for priority in ("low", "medium", "high", "critical"):
        assert listed(client, agent, {"priority": priority}) > 0, priority
    assert listed(client, agent, {"opened_from": (TODAY + timedelta(days=1)).isoformat()}) == 0     # no future dates
    assert listed(client, agent, {"created_to": (TODAY - timedelta(days=60)).isoformat()}) > 20     # spread over 90 days
    analytics = client.get(ANALYTICS, headers=agent, params={"range": "90d"}).json()
    assert len(analytics["top_customers"]) == 5 and len([w for w in analytics["workload"] if w["value"]]) >= 2
    with history.begin() as conn:
        assert add_sample_history(conn) == 0                              # a second run adds nothing
    assert client.get(TICKETS, headers=agent, params={"limit": 1}).json()["total"] == everything
    assert date.fromisoformat(analytics["period"]["from"]) == TODAY - timedelta(days=89)
