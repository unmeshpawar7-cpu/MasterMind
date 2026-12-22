"""Self-checker for the Module 15 lab: the API on the database, behind a login.

Run from the repository root:  uv run python check_access.py
It uses its own scratch SQLite database, loaded with Module 7's loader; your db/dev.db is not touched.
"""
import json
import os
import secrets
import shutil
import sys
import tempfile
import warnings
from datetime import date
from pathlib import Path

ROOT = Path.cwd()
EXPECTED = json.loads(r"""{"id": "ticket_id", "prefix": "/api/v1/tickets", "new": {"ticket_id": "T-131", "customer": "Northwind", "estimate_hours": 6.5, "opened_on": "2027-01-15"}, "party": "customer", "num": "estimate_hours", "date": "opened_on", "first_status": "new", "first_id": "T-101", "first_row": {"ticket_id": "T-101", "customer": "Northwind", "estimate_hours": 20.5, "opened_on": "2026-11-19", "status": "in_progress"}, "missing_id": "T-999", "other_status": "new", "rows": 30, "other_new_id": "T-132", "new_party": "Riverside Gym", "passwords": {"vera": "vera-pass-1", "cleo": "cleo-pass-1"}}""")
passed = 0
total = 7
warnings.filterwarnings("ignore", message=".*httpx2.*")
os.environ.setdefault("JWT_SECRET", secrets.token_hex(32))  # a throwaway secret if .env has none


def ok(msg):
    global passed
    passed += 1
    print(f"[PASS] {msg}")


def todo(msg):
    print(f"[TODO] {msg}")


def attempt(label, fn):
    try:
        return fn()
    except NotImplementedError as err:
        todo(f"{err}: {label}")
    except Exception as err:  # noqa: BLE001
        todo(f"{label}: {type(err).__name__}: {str(err).splitlines()[0] if str(err) else ''}")
    return None


print("Checking persistence and access\n")
try:
    import jwt
    from fastapi.testclient import TestClient
    from sqlalchemy import func, select
    from app import load as app_load
    from app.api import main as m
    from app.api import security as sec
    from app.api.repository import PARTY_TABLE, SqlRepository
    from app.database import get_engine
    from app.schema import metadata
except Exception as err:  # noqa: BLE001
    print(f"[TODO] Step 1: {err}. Did you run: uv add pyjwt python-multipart  and copy the kit's files?")
    print(f"\n0 of {total} checks passed.")
    sys.exit(1)

users = sec.load_users(ROOT / sec.USERS_FILE)
if set(users) >= {"vera", "cleo"} and (ROOT / app_load.DATA_FILE).exists():
    ok(f"PyJWT {jwt.__version__}; config/users.json has vera (viewer) and cleo (clerk)")
else:
    todo("Step 1: copy config/users.json from the kit")
    print(f"\n{passed} of {total} checks passed.")
    sys.exit(1)

ID, URL, NEW, P = EXPECTED["id"], EXPECTED["prefix"], EXPECTED["new"], EXPECTED["party"]


class Scratch:
    """A fresh SQLite database with Module 7's tables and data."""

    def __enter__(self):
        self.dir = Path(tempfile.mkdtemp())
        self.engine = get_engine(f"sqlite:///{self.dir}/check.db")
        metadata.create_all(self.engine)
        app_load.load(self.engine, str(ROOT / app_load.DATA_FILE))
        self.repo = SqlRepository(self.engine)
        return self

    def parties(self):
        with self.engine.connect() as conn:
            return conn.execute(select(func.count()).select_from(PARTY_TABLE)).scalar_one()

    def __exit__(self, *exc):
        self.engine.dispose()
        shutil.rmtree(self.dir, ignore_errors=True)


def new_row(**changes):
    row = {**NEW, EXPECTED["date"]: date.fromisoformat(NEW[EXPECTED["date"]]), "status": EXPECTED["first_status"]}
    row.update(changes)
    return row


def token(client, user, password):
    r = client.post("/token", data={"username": user, "password": password})
    return r.json().get("access_token") if r.status_code == 200 else None


# 2 - TODO 1
def check_get():
    with Scratch() as s:
        row = s.repo.get(EXPECTED["first_id"])
        want = EXPECTED["first_row"]
        got = {k: (v.isoformat() if isinstance(v, date) else v) for k, v in (row or {}).items()}
        if got != want:
            return todo(f"TODO 1: get('{EXPECTED['first_id']}') should return {want}; got {got}")
        if s.repo.get(EXPECTED["missing_id"]) is not None:
            return todo("TODO 1: an ID that doesn't exist should give None")
    ok(f"TODO 1: get() reads one row from the database, with the {P} name joined in")


attempt("get", check_get)


# 3 - TODO 2
def check_add():
    with Scratch() as s:
        before, parties = s.repo.count(), s.parties()
        added = s.repo.add(new_row(**{P: EXPECTED["new_party"]}))
        if added is None or added[ID] != NEW[ID] or added[P] != EXPECTED["new_party"]:
            return todo(f"TODO 2: add() should store the row and return it; got {added}")
        if (s.repo.count(), s.parties()) != (before + 1, parties + 1):
            return todo("TODO 2: one new row, and one new party for a name never seen")
        try:
            s.repo.add(new_row())
            return todo("TODO 2: adding the same ID again should raise KeyError")
        except KeyError:
            pass
        try:
            s.repo.add(new_row(**{ID: EXPECTED["other_new_id"], P: "Rollback Test Party", EXPECTED["num"]: -1}))
            return todo("TODO 2: a row that breaks a database rule should fail")
        except KeyError:
            return todo("TODO 2: only a duplicate ID is a KeyError; let other database errors through")
        except Exception:  # noqa: BLE001 - the check constraint
            pass
        if s.parties() != parties + 1:
            return todo("TODO 2: when the row fails, the new party must be rolled back too (one transaction)")
    ok("TODO 2: add() stores the row and a new party in one transaction; a failed row leaves no party behind")


attempt("add", check_add)


# 4 - TODO 3
def check_update():
    with Scratch() as s:
        changed = s.repo.update(EXPECTED["first_id"], {"status": EXPECTED["other_status"]})
        if not changed or changed["status"] != EXPECTED["other_status"]:
            return todo(f"TODO 3: update() should return the changed row; got {changed}")
        if SqlRepository(s.engine).get(EXPECTED["first_id"])["status"] != EXPECTED["other_status"]:
            return todo("TODO 3: the change should be saved in the database")
        if s.repo.update(EXPECTED["missing_id"], {"status": EXPECTED["other_status"]}) is not None:
            return todo("TODO 3: an ID that doesn't exist should give None")
    ok("TODO 3: update() saves the change in the database; None for an unknown ID")


attempt("update", check_update)


# 5 - TODO 4
def check_login():
    with Scratch() as s:
        c = TestClient(m.create_app(s.repo))
        if c.post("/token", data={"username": "vera", "password": "wrong"}).status_code != 401:
            return todo("/token should answer 401 for a wrong password")
        t = token(c, "vera", EXPECTED["passwords"]["vera"])
        if not t:
            return todo("/token should give vera a token (check config/users.json and JWT_SECRET)")
        r = c.get(URL)
        if r.status_code != 401 or r.headers.get("www-authenticate") != "Bearer":
            return todo(f"TODO 4: no token should answer 401 with WWW-Authenticate: Bearer; got {r.status_code}")
        if r.json().get("error", {}).get("code") != "unauthorized":
            return todo("TODO 4: a 401 should use the error shape, code unauthorized")
        if c.get(URL, headers={"Authorization": f"Bearer {t}"}).status_code != 200:
            return todo("TODO 4: a valid token should be accepted")
        forged = jwt.encode({"sub": "vera", "role": "clerk", "exp": 4102444800}, "not-the-secret-" * 3, algorithm="HS256")
        if c.get(URL, headers={"Authorization": f"Bearer {forged}"}).status_code != 401:
            return todo("TODO 4: a token signed with another secret must be refused")
        expired = sec.create_access_token({"username": "vera", "role": "viewer"}, minutes=-1)
        if c.get(URL, headers={"Authorization": f"Bearer {expired}"}).json().get("error", {}).get("message") != "Token expired":
            return todo("TODO 4: an expired token should answer 401 'Token expired'")
        claims = jwt.decode(t, options={"verify_signature": False})
        if set(claims) != {"sub", "role", "iat", "exp"}:
            return todo(f"the token should carry only sub, role, iat and exp; it carries {sorted(claims)}")
    ok("TODO 4: no token, a forged token or an expired one gets 401; vera's real token is accepted")


attempt("current_user", check_login)


# 6 - TODO 5
def check_roles():
    with Scratch() as s:
        c = TestClient(m.create_app(s.repo))
        vera = {"Authorization": f"Bearer {token(c, 'vera', EXPECTED['passwords']['vera'])}"}
        cleo = {"Authorization": f"Bearer {token(c, 'cleo', EXPECTED['passwords']['cleo'])}"}
        body = {**NEW}
        if c.get(f"{URL}/{EXPECTED['first_id']}", headers=vera).status_code != 200:
            return todo("TODO 5: a viewer may read")
        r = c.post(URL, json=body, headers=vera)
        if r.status_code != 403 or r.json().get("error", {}).get("code") != "forbidden":
            return todo(f"TODO 5: a viewer may not create: expected 403 forbidden, got {r.status_code}")
        if c.patch(f"{URL}/{EXPECTED['first_id']}", json={"status": EXPECTED["other_status"]}, headers=vera).status_code != 403:
            return todo("TODO 5: a viewer may not change")
        if c.post(URL, json=body, headers=cleo).status_code != 201:
            return todo("TODO 5: a clerk may create")
    ok("TODO 5: vera (viewer) can read but gets 403 on POST and PATCH; cleo (clerk) can create")


attempt("require_role", check_roles)


# 7 - end to end: data survives, the contract holds, injection does nothing
def check_end_to_end():
    with Scratch() as s:
        c = TestClient(m.create_app(s.repo))
        cleo = {"Authorization": f"Bearer {token(c, 'cleo', EXPECTED['passwords']['cleo'])}"}
        if c.post(URL, json=NEW, headers=cleo).status_code != 201:
            return todo("end to end: cleo's POST should answer 201")
        c.patch(f"{URL}/{NEW[ID]}", json={"status": EXPECTED["other_status"]}, headers=cleo)
        fresh = TestClient(m.create_app(SqlRepository(s.engine)))           # a new app: like a restart
        got = fresh.get(f"{URL}/{NEW[ID]}", headers=cleo)
        if got.status_code != 200 or got.json()["status"] != EXPECTED["other_status"]:
            return todo("end to end: after a restart the new row and its change should still be there")
        page = fresh.get(URL, params={"limit": 100}, headers=cleo).json()
        if page["total"] != EXPECTED["rows"] + 1:
            return todo(f"end to end: the list should now have {EXPECTED['rows'] + 1} rows")
        injected = fresh.get(f"{URL}/{EXPECTED['first_id']}' OR '1'='1", headers=cleo)
        if injected.status_code != 404:
            return todo("end to end: an ID with SQL in it must be just a missing ID (404)")
        if fresh.post(URL, json=NEW, headers=cleo).json().get("error", {}).get("code") != "conflict":
            return todo("end to end: Module 14's contract (409 conflict) must still hold")
    ok("End to end: the data survives a restart, the v1 contract still holds, and SQL in an ID is just a 404")


attempt("end to end", check_end_to_end)

print(f"\n{passed} of {total} checks passed.")
if passed == total:
    print("\nDone. Log in at /docs (Authorize), try both users, and open the pull request.")
sys.exit(0 if passed == total else 1)
