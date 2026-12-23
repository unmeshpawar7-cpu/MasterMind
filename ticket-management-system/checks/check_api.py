"""Self-checker for the Module 14 lab: the version 1 API (updated in Module 15 to log in as a clerk).

Run from the repository root:  uv run python check_api.py
Each check builds a fresh API on a fresh copy of the data, through FastAPI's TestClient: no server needed.
"""
import json
import sys
from pathlib import Path

ROOT = Path.cwd()
EXPECTED = json.loads(r"""{"id": "ticket_id", "cls": "Ticket", "prefix": "/api/v1/tickets", "data_file": "tickets_db.csv", "single": "ticket", "party": "customer", "num": "estimate_hours", "new": {"ticket_id": "T-131", "customer": "Northwind", "estimate_hours": 6.5, "opened_on": "2027-01-15"}, "bad_id": "T_131", "first_status": "new", "first_id": "T-101", "first_row": {"ticket_id": "T-101", "customer": "Northwind", "estimate_hours": 20.5, "opened_on": "2026-11-19", "status": "in_progress"}, "missing_id": "T-999", "other_status": "new", "rows": 30, "filter_status": "new", "filter_count": 13, "out_fields": ["ticket_id", "customer", "estimate_hours", "opened_on", "status"]}""")
passed = 0
total = 7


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


print("Checking your API\n")
import warnings
warnings.filterwarnings("ignore", message=".*httpx2.*")  # newer Starlette asks for httpx2; httpx works the same here
try:
    import fastapi
    from fastapi.testclient import TestClient
    from pydantic import ValidationError
    from app.api import main as m
    from app.api.store import Store
except Exception as err:  # noqa: BLE001
    print(f"[TODO] Step 1: {err}. Did you run: uv add fastapi uvicorn  and copy src/app/api/ from the kit?")
    print(f"\n0 of {total} checks passed.")
    sys.exit(1)

ID, URL, NEW = EXPECTED["id"], EXPECTED["prefix"], EXPECTED["new"]
if (ROOT / "data" / EXPECTED["data_file"]).exists() and (ROOT / "docs" / "api-spec-v1.md").exists():
    ok(f"fastapi {fastapi.__version__}; the data file and docs/api-spec-v1.md are in place")
else:
    todo("Step 1: copy docs/api-spec-v1.md from the kit and keep data/" + EXPECTED["data_file"])
    print(f"\n{passed} of {total} checks passed.")
    sys.exit(1)

In, Update = getattr(m, EXPECTED["cls"] + "In"), getattr(m, EXPECTED["cls"] + "Update")
from app.api.security import current_user


def client():
    """Module 15: the API now needs a login; these checks test the v1 contract, so they act as a clerk."""
    api = m.create_app(Store.from_csv())
    api.dependency_overrides[current_user] = lambda: {"username": "contract-check", "role": "clerk"}
    return TestClient(api)


def refused(model, data):
    try:
        model(**data)
        return False
    except ValidationError:
        return True


# 2 - TODO 1
def check_models():
    good = dict(NEW)
    In(**good)
    bad = {"ID pattern": {ID: EXPECTED["bad_id"]}, "empty name": {EXPECTED["party"]: "  "},
           "negative number": {EXPECTED["num"]: -1}, "unknown status": {"status": "lost"},
           "extra field": {"colour": "red"}}
    let_through = [k for k, change in bad.items() if not refused(In, {**good, **change})]
    if let_through:
        return todo(f"TODO 1: the create model accepts: {', '.join(let_through)}")
    if In(**{k: v for k, v in good.items() if k != "status"}).status != EXPECTED["first_status"]:
        return todo(f"TODO 1: a new {EXPECTED['single']} should start as {EXPECTED['first_status']}")
    if not refused(Update, {"status": "lost"}) or not refused(Update, {EXPECTED["num"]: -5}) or Update().status is not None:
        return todo("TODO 1: the update model: optional fields, the same status and number rules")
    ok("TODO 1: the models refuse a bad ID, an empty name, a negative number, an unknown status and extra fields")


attempt("models", check_models)


# 3 - TODO 2
def check_get():
    c = client()
    r = c.get(f"{URL}/{EXPECTED['first_id']}")
    if r.status_code != 200:
        return todo(f"TODO 2: GET {URL}/{EXPECTED['first_id']} should answer 200; got {r.status_code}")
    if r.json() != EXPECTED["first_row"]:
        return todo(f"TODO 2: GET {URL}/{EXPECTED['first_id']} should send the v1 fields {sorted(EXPECTED['first_row'])}; got {sorted(r.json())}")
    r = c.get(f"{URL}/{EXPECTED['missing_id']}")
    if r.status_code != 404:
        return todo(f"TODO 2: an ID that doesn't exist should answer 404; got {r.status_code}")
    ok(f"TODO 2: GET one answers 200 with the row, 404 for {EXPECTED['missing_id']}")


attempt("GET one", check_get)


# 4 - TODO 3
def check_create():
    c = client()
    r = c.post(URL, json=NEW)
    if r.status_code != 201:
        return todo(f"TODO 3: POST should answer 201 Created; got {r.status_code}")
    if r.headers.get("location") != f"{URL}/{NEW[ID]}":
        return todo(f"TODO 3: send a Location header: {URL}/{NEW[ID]}")
    if c.get(f"{URL}/{NEW[ID]}").status_code != 200:
        return todo("TODO 3: the new row should then be found by GET")
    if c.post(URL, json=NEW).status_code != 409:
        return todo("TODO 3: the same ID again should answer 409 Conflict")
    if c.post(URL, json={**NEW, ID: EXPECTED["bad_id"]}).status_code != 422:
        return todo("TODO 3: a body that breaks the rules should answer 422")
    ok(f"TODO 3: POST answers 201 with Location, 409 for a duplicate, 422 for a bad body")


attempt("POST", check_create)


# 5 - TODO 4
def check_patch():
    c = client()
    key, new_status = EXPECTED["first_id"], EXPECTED["other_status"]
    r = c.patch(f"{URL}/{key}", json={"status": new_status})
    if r.status_code != 200 or r.json()["status"] != new_status:
        return todo(f"TODO 4: PATCH status should answer 200 with the changed row; got {r.status_code}")
    if c.get(f"{URL}/{key}").json()["status"] != new_status:
        return todo("TODO 4: the change should be kept")
    if c.patch(f"{URL}/{EXPECTED['missing_id']}", json={"status": new_status}).status_code != 404:
        return todo("TODO 4: an ID that doesn't exist should answer 404")
    if c.patch(f"{URL}/{key}", json={}).status_code != 400:
        return todo("TODO 4: an empty body should answer 400")
    if c.patch(f"{URL}/{key}", json={"status": "lost"}).status_code != 422:
        return todo("TODO 4: an unknown status should answer 422")
    ok("TODO 4: PATCH answers 200 and keeps the change; 404, 400 for an empty body, 422 for a bad status")


attempt("PATCH", check_patch)


# 6 - TODO 5
def check_list():
    c = client()
    first = c.get(URL, params={"limit": 5}).json()
    if (first["total"], len(first["items"]), first["next_offset"]) != (EXPECTED["rows"], 5, 5):
        return todo(f"TODO 5: ?limit=5 should give 5 of {EXPECTED['rows']} items and next_offset 5; got "
                    f"{len(first['items'])} items, next_offset {first['next_offset']}")
    last = c.get(URL, params={"limit": 10, "offset": EXPECTED["rows"] - 5}).json()
    if len(last["items"]) != 5 or last["next_offset"] is not None:
        return todo("TODO 5: the last page should have 5 items and next_offset null")
    ids = [i[ID] for i in c.get(URL, params={"limit": 100}).json()["items"]]
    if ids != sorted(ids):
        return todo("TODO 5: items should be sorted by ID")
    st = c.get(URL, params={"status": EXPECTED["filter_status"], "limit": 100}).json()
    if st["total"] != EXPECTED["filter_count"] or any(i["status"] != EXPECTED["filter_status"] for i in st["items"]):
        return todo(f"TODO 5: ?status={EXPECTED['filter_status']} should give {EXPECTED['filter_count']} items")
    if c.get(URL, params={"limit": 0}).status_code != 422 or c.get(URL, params={"limit": 101}).status_code != 422:
        return todo("TODO 5: limit must be 1 to 100 (422 otherwise)")
    ok(f"TODO 5: the list pages with limit and offset, filters by status ({EXPECTED['filter_count']} {EXPECTED['filter_status']}), and refuses limit 0 or 101")


attempt("list", check_list)


# 7 - TODO 6 and the contract
def check_errors_and_contract():
    c = client()
    nf = c.get(f"{URL}/{EXPECTED['missing_id']}").json()
    if nf != {"error": {"code": "not_found", "message": f"{EXPECTED['missing_id']} not found"}}:
        return todo(f"TODO 6: a 404 should look like {{'error': {{'code': 'not_found', 'message': ...}}}}; got {nf}")
    c.post(URL, json=NEW)
    if c.post(URL, json=NEW).json().get("error", {}).get("code") != "conflict":
        return todo("TODO 6: a 409 should have code conflict")
    bad = c.post(URL, json={**NEW, ID: EXPECTED["bad_id"]}).json().get("error", {})
    if bad.get("code") != "validation_error" or not any(ID in d.get("field", "") for d in bad.get("details") or []):
        return todo("TODO 6: a 422 should have code validation_error and details naming the field")
    if c.get("/no/such/path").json().get("error", {}).get("code") != "not_found":
        return todo("TODO 6: an unknown path should also use the error shape")
    spec = c.get("/openapi.json").json()
    paths = spec["paths"]
    want = {URL: {"get", "post"}, URL + "/{key}": {"get", "patch"}}
    for path, methods in want.items():
        if path not in paths or not methods <= set(paths[path]):
            return todo(f"contract: {path} should offer {sorted(methods)}")
    if not {"201", "409"} <= set(paths[URL]["post"]["responses"]) or "404" not in paths[URL + "/{key}"]["get"]["responses"]:
        return todo("contract: document 201 and 409 on POST and 404 on GET one")
    out_fields = sorted(spec["components"]["schemas"][EXPECTED["cls"] + "Out"]["properties"])
    if out_fields != sorted(EXPECTED["out_fields"]):
        return todo(f"contract: v1 promises the fields {sorted(EXPECTED['out_fields'])}; the API now sends {out_fields}")
    ok("TODO 6: every error has one shape; the OpenAPI contract has the v1 paths, codes and fields")


attempt("errors and contract", check_errors_and_contract)

print(f"\n{passed} of {total} checks passed.")
if passed == total:
    print("\nDone. Run it with uvicorn, try it at /docs, and open the pull request.")
sys.exit(0 if passed == total else 1)
