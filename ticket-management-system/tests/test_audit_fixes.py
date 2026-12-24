"""Regression tests for the bugs found in the audit of 24 December 2026 (BUG-01 and up)."""
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import insert, select, text

from app import load, seed
from app.api.main import create_app
from app.api.services.login_limiter import LoginLimiter
from app.database import get_engine
from app.schema import customers, metadata, ticket_activity, tickets

V1 = {"ticket_id": "T-950", "customer": "Acme", "estimate_hours": 2, "opened_on": "2026-12-01"}
INFINITE = '{"ticket_id": "T-951", "customer": "Acme", "opened_on": "2026-12-01", "estimate_hours": %s}'


@pytest.fixture
def safe(engine):
    """A client that answers 500 like a real server instead of raising the exception."""
    return TestClient(create_app(engine=engine), raise_server_exceptions=False)


@pytest.fixture(autouse=True)
def stage_folder(tmp_path, monkeypatch):
    """Pipeline runs in these tests keep their checkpoint files out of data/stage."""
    from app.etl import runner
    monkeypatch.setattr(runner, "STAGE_ROOT", tmp_path / "stage")


@pytest.fixture
def no_dotenv(monkeypatch):
    """Keep a developer's .env out of the tests that check settings."""
    import app.config
    import app.settings
    for module in (app.config, app.settings):
        monkeypatch.setattr(module, "load_dotenv", lambda *args, **kwargs: None)
    for name in ("APP_ENV", "ALLOW_REGISTRATION", "API_DOCS", "PUBLIC_STATS", "MAX_BODY_BYTES", "DEBUG", "LOG_LEVEL"):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


# ---------------------------------------------------------------- BUG-01: untitled tickets on the dashboard

@pytest.mark.parametrize("username", ["admin", "cleo", "vera"])
def test_the_dashboard_shows_an_imported_ticket_without_a_title(engine, client, as_user, username):
    from app.etl import store
    with engine.begin() as conn:
        run = store.create_run(conn, kind="csv", name="feed.csv", checksum="c" * 64, strict=False, triggered_by=None)
        store.apply_rows(conn, [{"ticket_id": "T-900", "customer": "Acme", "estimate_hours": 1.0,
                                 "opened_on": store.as_date("2026-12-01"), "status": "new"}], run)
    r = client.get("/api/v2/dashboard", headers=as_user(username))
    assert r.status_code == 200 and r.json()["tickets"]["T-900"]["title"] is None


# ---------------------------------------------------------------- BUG-02: start-up never resets data

def _run(args: list[str], url: str, **env) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", *args], capture_output=True, text=True,
                          env={**os.environ, "DATABASE_URL": url, "APP_ENV": "dev", **env})


def test_starting_again_keeps_the_data_and_succeeds(tmp_path):
    url = f"sqlite:///{(tmp_path / 'start.db').as_posix()}"
    db = get_engine(url)
    metadata.create_all(db)
    first = _run(["app.load", "--if-empty"], url)
    assert first.returncode == 0 and "loaded" in first.stdout
    with db.begin() as conn:
        conn.execute(tickets.update().where(tickets.c.ticket_id == "T-101").values(status="closed", notes="keep me"))
    again = _run(["app.load", "--if-empty"], url)
    assert again.returncode == 0 and "kept" in again.stdout
    with db.begin() as conn:
        assert conn.execute(select(tickets.c.status, tickets.c.notes).where(tickets.c.ticket_id == "T-101")).one() == \
            ("closed", "keep me")
        conn.execute(insert(ticket_activity).values(ticket_id="T-101", action="deleted"))
        conn.execute(tickets.delete())
    assert _run(["app.load", "--if-empty"], url).returncode == 0      # emptied on purpose: still in use
    with db.connect() as conn:
        assert conn.execute(select(tickets.c.ticket_id)).first() is None
    db.dispose()


def test_the_containers_start_with_the_safe_command():
    for name in ("compose.yaml", "compose.staging.yaml"):
        assert "python -m app.load --if-empty" in Path(name).read_text(encoding="utf-8"), name


def test_a_plain_load_refuses_to_erase_edits_and_v1_tickets(engine, client, as_user):
    load.load(engine, force=True)
    client.patch("/api/v2/tickets/T-101", json={"status": "closed"}, headers=as_user("admin"))
    with pytest.raises(load.AppDataPresent, match="recorded changes"):
        load.load(engine)
    load.load(engine, force=True)
    assert client.post("/api/v1/tickets", json=V1, headers=as_user("cleo")).status_code == 201
    with pytest.raises(load.AppDataPresent, match="tickets raised in the app"):
        load.load(engine)


# ---------------------------------------------------------------- BUG-03: no training accounts in production

def test_the_seed_creates_no_training_accounts_in_production(no_dotenv, engine):
    no_dotenv.setenv("APP_ENV", "prod")
    metadata.drop_all(engine)
    metadata.create_all(engine)
    load.load(engine)
    result = seed.seed(engine)
    assert result["accounts_created"] == [] and result["tickets_filled"] == 0 and result["categories_added"] == 6
    app = TestClient(create_app(engine=engine))
    assert app.post("/token", data={"username": "admin", "password": "admin-pass-1"}).status_code == 401
    seed.create_admin(engine, "olivia", "a-private-pass-9")
    signed_in = app.post("/api/v2/auth/login", json={"username": "olivia", "password": "a-private-pass-9"})
    assert signed_in.status_code == 200 and signed_in.json()["user"]["role"] == "admin"


def test_the_admin_command_never_prints_the_password(engine, monkeypatch, capsys):
    monkeypatch.setattr(seed, "get_engine", lambda: engine)

    def add(password: str) -> tuple[int, str]:
        monkeypatch.setenv("ADMIN_PASSWORD", password)
        code = seed.main(["--admin", "olivia"])
        shown = "".join(capsys.readouterr())
        assert password not in shown
        return code, shown
    code, shown = add("onlyletters")
    assert code == 1 and "digit" in shown
    assert add("a-private-pass-9")[0] == 0
    assert add("a-private-pass-9")[0] == 1       # the name is taken


# ---------------------------------------------------------------- BUG-04: unsafe settings

@pytest.mark.parametrize("name", ["prd", "live", "Prod", "production"])
def test_an_unknown_environment_gets_the_production_protections(no_dotenv, engine, name):
    no_dotenv.setenv("APP_ENV", name)
    app = TestClient(create_app(engine=engine))
    assert app.get("/docs").status_code == 404
    assert "strict-transport-security" in app.get("/health").headers


@pytest.mark.parametrize("env, problem", [
    ({"APP_ENV": "prd"}, "APP_ENV must be one of"),
    ({"APP_ENV": "prod"}, "needs a PostgreSQL database"),
    ({"APP_ENV": "prod", "JWT_SECRET": "change-me-" + "x" * 40}, "real JWT_SECRET"),
    ({"APP_ENV": "prod", "MAX_BODY_BYTES": "1MB"}, "MAX_BODY_BYTES must be a whole number"),
])
def test_a_real_start_refuses_unsafe_settings(no_dotenv, env, problem):
    from app.settings import SettingsError
    for name, value in env.items():
        no_dotenv.setenv(name, value)
    with pytest.raises(SettingsError, match=problem):
        create_app()


# ---------------------------------------------------------------- BUG-05: the image holds the assistant's prompt

def test_the_image_copies_every_folder_the_app_reads():
    dockerfile = Path("Dockerfile").read_text(encoding="utf-8")
    for folder in ("src", "migrations", "config", "data", "prompts"):
        assert f" {folder} ./{folder}" in dockerfile, folder


# ---------------------------------------------------------------- BUG-06: the limited database login

def test_the_limited_login_can_do_its_work_but_not_delete_tickets(engine, as_user, monkeypatch, capsys):
    """On PostgreSQL the login is created and used; SQLite has no logins, so there the command must say so."""
    from app import db_roles
    deletes = [g for g in db_roles.GRANTS if "DELETE" in g]
    assert deletes == ["GRANT DELETE ON categories, pipeline_rejections TO {user}"]
    monkeypatch.setenv("APP_DB_USER", "app_rw_test")
    monkeypatch.setenv("APP_DB_PASSWORD", "role-pass-1")
    monkeypatch.setattr(db_roles, "get_engine", lambda: engine)
    if engine.dialect.name != "postgresql":
        assert db_roles.main() == 1 and "needs PostgreSQL" in capsys.readouterr().out
        return
    assert db_roles.main() == 0
    limited = get_engine(engine.url.set(username="app_rw_test", password="role-pass-1").render_as_string(hide_password=False))
    try:
        app, admin = TestClient(create_app(engine=limited), raise_server_exceptions=False), as_user("admin")
        made = app.post("/api/v2/categories", json={"name": "Printers"}, headers=admin).json()
        assert app.delete(f"/api/v2/categories/{made['category_id']}", headers=admin).status_code == 204
        run = app.post("/api/v2/pipeline/runs", json={"source": "data/tickets.csv"}, headers=admin)
        assert run.status_code == 201 and "permission denied" not in (run.json()["error"] or "")
        refused = app.delete("/api/v2/tickets/T-101", headers=admin)
        assert refused.status_code == 403 and "close the ticket" in refused.json()["error"]["message"]
        for sql in ("DELETE FROM tickets", "DROP TABLE tickets"):
            with pytest.raises(Exception, match="permission denied|must be owner"), limited.begin() as conn:
                conn.execute(text(sql))
    finally:
        limited.dispose()


# ---------------------------------------------------------------- BUG-07: numbers the database cannot hold

@pytest.mark.parametrize("value", ["Infinity", "1e999", "1e308", "1000000", "100000", "-1", "NaN"])
def test_v1_refuses_hours_the_column_cannot_hold(safe, as_user, value):
    headers = {**as_user("cleo"), "Content-Type": "application/json"}
    assert safe.post("/api/v1/tickets", content=INFINITE % value, headers=headers).status_code == 422
    assert safe.patch("/api/v1/tickets/T-101", content='{"estimate_hours": %s}' % value, headers=headers).status_code == 422


def test_v1_still_accepts_the_largest_hours_the_column_holds(safe, as_user):
    r = safe.post("/api/v1/tickets", json={**V1, "estimate_hours": 99_999.9}, headers=as_user("cleo"))
    assert r.status_code == 201 and r.json()["estimate_hours"] == 99_999.9


@pytest.mark.parametrize("change", [{"estimate_hours": "Infinity"}, {"queue_size": "9" * 400}, {"attachments": "9" * 30}])
def test_scoring_refuses_impossible_numbers(safe, as_user, change):
    fields = {"estimate_hours": "4", "attachments": "1", "is_urgent": "0", "customer_past_breaches": "0",
              "queue_size": "5", "channel": '"email"', **change}
    body = "{" + ", ".join(f'"{k}": {v}' for k, v in fields.items()) + "}"
    r = safe.post("/api/v1/tickets/score", content=body, headers={**as_user("vera"), "Content-Type": "application/json"})
    assert r.status_code == 422


# ---------------------------------------------------------------- BUG-08: many people create tickets together

def test_parallel_creations_all_succeed_with_different_ids(safe, as_user):
    headers = as_user("uma")
    def create(n):
        return safe.post("/api/v2/tickets", json={"title": f"Outage report {n}"}, headers=headers)
    with ThreadPoolExecutor(12) as pool:
        answers = list(pool.map(create, range(24)))
    assert [r.status_code for r in answers] == [201] * 24
    assert len({r.json()["ticket_id"] for r in answers}) == 24


def test_the_next_id_follows_the_highest_number_even_after_deletion(client, as_user):
    from app.api.repositories.tickets import next_ticket_id
    admin = as_user("admin")
    with client.app.state.engine.begin() as conn:
        customer = conn.execute(select(customers.c.customer_id)).scalar()
        for ticket_id in ("T-9999", "T-10000"):
            conn.execute(insert(tickets).values(ticket_id=ticket_id, customer_id=customer, estimate_hours=0,
                                                opened_on=load.load_records(load.DATA_FILE)[0][0].opened_on, status="new"))
    assert client.delete("/api/v2/tickets/T-10000", headers=admin).status_code == 204
    with client.app.state.engine.connect() as conn:
        assert next_ticket_id(conn) == "T-10001"


# ---------------------------------------------------------------- BUG-09 and BUG-10: password guessing

def test_guessing_the_current_password_is_limited(client, as_user):
    headers = as_user("uma")
    def guess(password):
        return client.post("/api/v2/auth/me/password", headers=headers,
                           json={"current_password": password, "new_password": "brand-new-pass-7"}).status_code
    assert [guess(f"wrong-{n}") for n in range(6)] == [400] * 5 + [429]
    assert guess("uma-pass-1") == 429                          # also refuses the right one until the window passes
    assert client.post("/token", data={"username": "uma", "password": "uma-pass-1"}).status_code == 200


def test_wrong_guesses_from_elsewhere_do_not_lock_the_owner_out(engine):
    app = create_app(engine=engine)
    stranger, owner = TestClient(app, client=("203.0.113.9", 1)), TestClient(app, client=("198.51.100.7", 1))
    wrong, right = {"username": "admin", "password": "nope"}, {"username": "admin", "password": "admin-pass-1"}
    assert [stranger.post("/token", data=wrong).status_code for _ in range(6)] == [401] * 5 + [429]
    assert owner.post("/token", data=right).status_code == 200


def test_guessing_from_many_addresses_is_still_stopped():
    now = [0.0]
    limiter = LoginLimiter(max_failures=5, window_seconds=60, clock=lambda: now[0])
    allowed = sum(limiter.claim("admin", f"10.0.0.{n}") == 0 for n in range(80))
    assert allowed == 50
    now[0] = 60
    assert limiter.claim("admin", "10.0.0.1") == 0


def test_many_successful_logins_never_count_as_failures():
    limiter = LoginLimiter(max_failures=5, window_seconds=60)
    for _ in range(200):
        assert limiter.claim("admin", "10.0.0.1") == 0
        limiter.reset("admin", "10.0.0.1")
    assert limiter._failures == {}

# ---------------------------------------------------------------- BUG-11: IDs larger than the column

HUGE = ("3000000000", "9" * 25)


@pytest.mark.parametrize("path", ["tickets?category_id={}", "tickets?assignee={}", "tickets?customer_id={}", "tickets?offset={}",
                                  "dashboard?customer_id={}", "dashboard?assignee={}", "dashboard/analytics?category_id={}",
                                  "activity?actor_id={}", "users/{}", "users?offset={}", "pipeline/runs/{}", "pipeline/runs?offset={}"])
@pytest.mark.parametrize("value", HUGE)
def test_huge_ids_are_refused_not_a_server_error(safe, as_user, path, value):
    assert safe.get("/api/v2/" + path.format(value), headers=as_user("admin")).status_code == 422


@pytest.mark.parametrize("value", HUGE)
def test_huge_ids_in_changes_are_refused(safe, as_user, value):
    admin = as_user("admin")
    for field in ("assignee_id", "category_id"):
        assert safe.patch("/api/v2/tickets/T-101", json={field: int(value)}, headers=admin).status_code == 422
    assert safe.delete(f"/api/v2/categories/{value}", headers=admin).status_code == 422
    assert safe.get("/api/v2/users/999999", headers=admin).status_code == 404        # an ordinary unknown ID


# ---------------------------------------------------------------- BUG-12: extreme dates

@pytest.mark.parametrize("name", ["created_from", "created_to", "opened_from", "opened_to", "resolved_from", "resolved_to", "backlog_on"])
@pytest.mark.parametrize("day", ["0001-01-01", "1000-06-01", "9999-12-31"])
def test_extreme_dates_filter_like_any_other(safe, as_user, name, day):
    r = safe.get(f"/api/v2/tickets?{name}={day}", headers=as_user("admin"))
    assert r.status_code == 200
    if name in ("created_from", "created_to"):
        everything = safe.get("/api/v2/tickets", headers=as_user("admin")).json()["total"]
        assert r.json()["total"] == (everything if (name == "created_to") == (day > "2000") else 0)


def test_a_custom_range_before_1971_is_refused(safe, as_user):
    for view in ("dashboard", "dashboard/analytics"):
        r = safe.get(f"/api/v2/{view}?range=custom&from=0001-01-01&to=0001-01-31", headers=as_user("admin"))
        assert r.status_code == 422 and "1971" in r.json()["error"]["message"]


# ---------------------------------------------------------------- BUG-13: characters that cannot be stored or seen

def test_null_characters_never_reach_the_database(safe, as_user):
    nul, admin = "a" + chr(0) + "bcd", as_user("admin")
    ticket = {"title": "A good title"}
    for method, path, body in (("POST", "/api/v2/tickets", {"title": nul}), ("POST", "/api/v2/tickets", {**ticket, "description": nul}),
                               ("POST", "/api/v2/tickets/T-101/comments", {"body": nul}), ("PATCH", "/api/v2/tickets/T-101", {"notes": nul}),
                               ("POST", "/api/v2/categories", {"name": nul}), ("POST", "/api/v1/tickets", {**V1, "customer": nul}),
                               ("POST", "/api/v1/assistant/chat", {"message": nul}), ("POST", "/api/v1/assistant/ask", {"question": nul})):
        assert safe.request(method, path, json=body, headers=admin).status_code == 422, (path, body)
    for path in ("tickets?q=a%00b", "activity?ticket_id=a%00b", "users?q=a%00b", "tickets/T-1%0001"):
        assert safe.get("/api/v2/" + path, headers=admin).status_code == 422, path
    assert safe.post("/token", data={"username": nul, "password": "x"}).status_code == 401


def test_a_title_needs_visible_text(safe, as_user):
    invisible = "\u200b" * 5
    admin = as_user("admin")
    assert safe.post("/api/v2/tickets", json={"title": invisible}, headers=admin).status_code == 422
    assert safe.post("/api/v2/tickets/T-101/comments", json={"body": invisible}, headers=admin).status_code == 422
    for title in ("\u0932\u0948\u092a\u091f\u0949\u092a \u092c\u0902\u0926 \u0939\u0948", "VPN \U0001f525", "???"):
        assert safe.post("/api/v2/tickets", json={"title": title}, headers=admin).status_code == 201, title


# ---------------------------------------------------------------- BUG-14: the same thing twice at once

@pytest.mark.parametrize("path, body", [
    ("/api/v2/users", {"username": "twin", "full_name": "Twin", "password": "twin-pass-1", "email": "twin@example.com"}),
    ("/api/v2/categories", {"name": "Twins"}), ("/api/v1/tickets", {**V1, "customer": "A New Customer"})])
def test_simultaneous_duplicates_get_a_conflict(safe, as_user, path, body):
    headers = as_user("admin")
    with ThreadPoolExecutor(12) as pool:
        codes = sorted(r.status_code for r in pool.map(lambda _: safe.post(path, json=body, headers=headers), range(12)))
    assert codes == [201] + [409] * 11


# ---------------------------------------------------------------- BUG-15: more tickets than one IN list may hold

def test_history_filters_work_with_more_tickets_than_sqlite_takes_in_one_list(engine, safe, as_user):
    """SQLite takes at most 32,766 values in one statement."""
    from app.api.security import as_utc
    with engine.begin() as conn:
        customer = conn.execute(select(customers.c.customer_id)).scalar()
        day = conn.execute(select(tickets.c.opened_on)).scalar()
        made = as_utc(conn.execute(select(tickets.c.created_at)).scalar())
        conn.execute(insert(tickets), [{"ticket_id": f"T-{100_000 + n}", "customer_id": customer, "estimate_hours": 1,
                                        "opened_on": day, "status": "new", "created_at": made} for n in range(33_000)])
    page = safe.get("/api/v2/tickets?resolved_in_app=false&sort=ticket_id&order=asc&limit=3&offset=5", headers=as_user("admin"))
    assert page.status_code == 200 and page.json()["total"] >= 33_000
    ids = [t["ticket_id"] for t in page.json()["items"]]
    assert ids == sorted(ids) and len(ids) == 3


# ---------------------------------------------------------------- BUG-16: the database restarts

def test_connections_are_checked_before_use_on_a_database_server():
    assert get_engine("postgresql://nobody@127.0.0.1:1/none").pool._pre_ping is True


# ---------------------------------------------------------------- BUG-17: v1 changes are in the history

def test_v1_changes_are_recorded_with_their_author(client, as_user):
    clerk, admin = as_user("cleo"), as_user("admin")
    assert client.post("/api/v1/tickets", json=V1, headers=clerk).status_code == 201
    change = {"status": "resolved", "estimate_hours": 5}
    assert client.patch("/api/v1/tickets/T-950", json=change, headers=clerk).status_code == 200
    assert client.patch("/api/v1/tickets/T-950", json=change, headers=clerk).status_code == 200      # nothing differs
    history = client.get("/api/v2/tickets/T-950/activity", headers=admin).json()
    found = {a["action"]: (a["old_value"], a["new_value"]) for a in history}
    assert len(history) == 3 and found["created"] == (None, None) and found["status_changed"] == ("new", "resolved")
    assert tuple(map(float, found["updated"])) == (2, 5)
    assert {a["actor"]["username"] for a in history} == {"cleo"}
    resolved = client.get("/api/v2/tickets?resolved_in_app=true&q=T-950", headers=admin).json()
    assert resolved["total"] == 1


# ---------------------------------------------------------------- BUG-18: resuming a run that is still working

def test_only_a_quiet_run_can_be_resumed(engine, client, as_user):
    from datetime import datetime, timedelta, timezone
    from app.schema import pipeline_runs
    now, admin = datetime.now(timezone.utc), as_user("admin")
    def run(started, log=()):
        with engine.begin() as conn:
            return conn.execute(insert(pipeline_runs).values(
                source_kind="csv", source_name="data/tickets.csv", source_checksum="c" * 64, status="running", strict=False,
                completed_stages=[], log=list(log), started_at=started)).inserted_primary_key[0]
    old = now - timedelta(hours=2)
    fresh, silent = run(now), run(old)
    working = run(old, [{"at": now.isoformat(timespec="seconds"), "stage": "run", "message": "resuming"}])
    for run_id in (fresh, working):
        r = client.post(f"/api/v2/pipeline/runs/{run_id}/resume", headers=admin)
        assert r.status_code == 409 and "still be working" in r.json()["error"]["message"]
    assert client.get("/api/v2/pipeline/summary", headers=admin).json()["stale_runs"] == [silent]
    assert client.post(f"/api/v2/pipeline/runs/{silent}/resume", headers=admin).status_code == 200


def test_only_one_of_two_resumes_wins(engine):
    from app.etl import store
    with engine.begin() as conn:
        run = store.create_run(conn, kind="csv", name="x.csv", checksum="c" * 64, strict=False, triggered_by=None)
        store.update_run(conn, run, status="failed")
        assert [store.claim_run(conn, run, "failed") for _ in range(2)] == [True, False]


# ---------------------------------------------------------------- BUG-19: a 500 is traceable and carries the headers

def test_an_unexpected_error_has_its_request_id_and_is_logged_once(safe, caplog):
    safe.app.add_api_route("/api/boom", lambda: 1 / 0)
    r = TestClient(safe.app).get("/api/boom", headers={"X-Request-ID": "trace-me-1"})      # does not raise any more
    assert r.status_code == 500 and r.json()["error"]["code"] == "internal_error" and "trace-me-1" in r.text
    assert r.headers["x-request-id"] == "trace-me-1" and r.headers["x-content-type-options"] == "nosniff"
    assert len([record for record in caplog.records if record.exc_info]) == 1


# ---------------------------------------------------------------- BUG-20: each question's own cost and model

def test_assistant_statistics_stay_right_after_many_calls(client, as_user):
    from app.api.assistant import gateway_for
    from app.llm.gateway import KEEP_CALLS
    headers = as_user("admin")
    ask = lambda text: client.post("/api/v1/assistant/ask?local_only=true", json={"question": text}, headers=headers).json()
    first = ask("How many tickets are new?")
    gateway = gateway_for(client.app, local_only=True)
    for _ in range(KEEP_CALLS + 200):
        gateway.complete("system", "Question: the same again")
    assert len(gateway.calls) == KEEP_CALLS and gateway.usage()["calls"] > KEEP_CALLS
    again = ask("How many tickets are pending?")
    assert again["model"] == first["model"] != "" and again["cached"] is False


# ---------------------------------------------------------------- BUG-22: the chat and the dashboard agree

def test_the_chat_reports_the_dashboards_sla_counts(client, as_user):
    import json
    headers = as_user("admin")
    states = {s["key"]: s["value"] for s in client.get("/api/v2/dashboard", headers=headers).json()["sla"]["states"]}
    answer = client.post("/api/v1/assistant/chat", json={"message": "How many SLA breaches do we have?"}, headers=headers)
    text_ = json.loads(answer.text.splitlines()[0])["result"]["text"]
    assert f"{states['breached']} breached" in text_ and "unavailable" not in text_


# ---------------------------------------------------------------- BUG-24 to BUG-27

def test_small_corrections(safe, as_user):
    admin = as_user("admin")
    assert safe.get("/api/v2/pipeline/runs/987", headers=admin).json()["error"]["message"] == "Run 987 not found"
    asked = safe.post("/api/v1/assistant/ask?local_only=true", json={"question": "What is the status of t-101?"}, headers=admin)
    assert "T-101" in asked.json()["answer"]
    for method in ("PUT", "DELETE"):
        r = safe.options("/api/v2/sla-targets", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": method})
        assert r.status_code == 200, method
    safe.request("FOOBAR", "/health")
    assert "FOOBAR" not in safe.get("/metrics").text and 'method="OTHER"' in safe.get("/metrics").text


# ---------------------------------------------------------------- NEW-01: .env was read on every request

def test_the_env_file_is_read_again_only_after_a_change(tmp_path, monkeypatch):
    import app.config
    reads, read = [], app.config._read_dotenv
    monkeypatch.setattr(app.config, "_read_dotenv", lambda path: reads.append(path) or read(path))
    for name in ("AUDIT_ONE", "AUDIT_TWO"):
        monkeypatch.setenv(name, "")            # so that both are put back after the test
        monkeypatch.delenv(name)
    file = tmp_path / ".env"
    app.config.load_dotenv(file)                # no file: nothing happens
    file.write_text("# note\nAUDIT_ONE = first\nAUDIT_ONE=second\n", encoding="utf-8")
    for _ in range(3):
        app.config.load_dotenv(file)
    assert os.environ["AUDIT_ONE"] == "first" and len(reads) == 1
    monkeypatch.delenv("AUDIT_ONE")
    app.config.load_dotenv(file)
    assert os.environ["AUDIT_ONE"] == "first" and len(reads) == 1
    file.write_text("AUDIT_ONE=other\nAUDIT_TWO=added later\n", encoding="utf-8")
    app.config.load_dotenv(file)
    assert (os.environ["AUDIT_ONE"], os.environ["AUDIT_TWO"], len(reads)) == ("first", "added later", 2)


# ---------------------------------------------------------------- BUG-28 and NEW-02: the Streamlit client's errors

def test_the_ui_client_tells_a_dead_session_from_a_dead_api():
    import httpx

    from app.ui.client import ApiClient, UiError

    def problem(handler) -> UiError:
        ui = ApiClient(token="t", base_url="http://test")
        ui.http = httpx.Client(base_url="http://test", transport=httpx.MockTransport(handler))
        with pytest.raises(UiError) as caught:
            ui.list_page()
        return caught.value

    def refuse(request):
        raise httpx.ConnectError("[WinError 10061] refused", request=request)

    def answer(status: int):
        return lambda request: httpx.Response(status, json={"error": {"code": "x", "message": "No", "details": None}})
    assert problem(answer(401)).signed_out is True
    assert problem(answer(500)).signed_out is False
    stopped = problem(refuse)
    assert stopped.signed_out is False and "not answering" in str(stopped) and "WinError" not in str(stopped)
