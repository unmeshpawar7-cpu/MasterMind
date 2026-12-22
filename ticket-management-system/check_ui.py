"""Self-checker for the Module 16 lab: the UI client and the Streamlit screens.

Run from the repository root:  export PYTHONPATH=src && uv run python check_ui.py
It starts its own API (on a scratch database, a free port) and drives ui/streamlit_app.py with Streamlit's AppTest;
your db/dev.db and any running servers are not touched.
"""
import json
import os
import secrets
import shutil
import socket
import sys
import tempfile
import threading
import time
import warnings
from pathlib import Path

ROOT = Path.cwd()
EXPECTED = json.loads(r"""{"id": "ticket_id", "plural": "tickets", "party": "customer", "num": "estimate_hours", "rows": 30, "first_id": "T-101", "bad_id": "T_131", "new": {"ticket_id": "T-131", "customer": "Northwind", "estimate_hours": 6.5, "opened_on": "2027-01-15"}, "filter_status": "new", "filter_count": 13, "passwords": {"vera": "vera-pass-1", "cleo": "cleo-pass-1"}}""")
passed = 0
total = 7
warnings.filterwarnings("ignore")
os.environ.setdefault("JWT_SECRET", secrets.token_hex(32))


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


print("Checking your UI\n")
try:
    import httpx
    import streamlit
    import uvicorn
    from streamlit.testing.v1 import AppTest
    from app import load as app_load
    from app.api.main import create_app
    from app.api.repository import SqlRepository
    from app.database import get_engine
    from app.schema import metadata
    from app.ui.client import ApiClient, UiError, friendly_error
except Exception as err:  # noqa: BLE001
    print(f"[TODO] Step 1: {err}. Run README steps 0-2 (uv add ... streamlit, then copy the Module 15 and Module 16 files) and export PYTHONPATH=src")
    print(f"\n0 of {total} checks passed.")
    sys.exit(1)

import logging  # noqa: E402
logging.disable(logging.WARNING)   # keep the output to the seven PASS/TODO lines (no request logs or AppTest warnings)

UI = ROOT / "ui" / "streamlit_app.py"
if (ROOT / "ui" / "app.py").exists():
    print("[TODO] Step 1: rename ui/app.py: `streamlit run` puts ui/ on the import path, so it would hide the app package")
    print(f"\n0 of {total} checks passed.")
    sys.exit(1)
if not UI.exists():
    print("[TODO] Step 1: copy ui/streamlit_app.py from the kit")
    print(f"\n0 of {total} checks passed.")
    sys.exit(1)
ok(f"streamlit {streamlit.__version__}; ui/streamlit_app.py and src/app/ui/client.py are in place")

# A scratch database and our own API server on a free port
scratch = Path(tempfile.mkdtemp())
engine = get_engine(f"sqlite:///{scratch}/check.db")
metadata.create_all(engine)
app_load.load(engine, str(ROOT / app_load.DATA_FILE))
with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
server = uvicorn.Server(uvicorn.Config(create_app(SqlRepository(engine)), host="127.0.0.1", port=port, log_level="error", access_log=False))
threading.Thread(target=server.run, daemon=True).start()
for _ in range(100):
    if server.started:
        break
    time.sleep(0.05)
URL = f"http://127.0.0.1:{port}"
os.environ["API_BASE_URL"] = URL
PW = EXPECTED["passwords"]
ID, NEW = EXPECTED["id"], EXPECTED["new"]


# 2 - TODO 1
def check_login():
    c = ApiClient()
    try:
        c.login("cleo", "wrong")
        return todo("TODO 1: a wrong password should raise UiError")
    except UiError as err:
        if "Wrong username or password" not in str(err):
            return todo(f"TODO 1: the UiError should say 'Wrong username or password'; got {err}")
    token = c.login("cleo", PW["cleo"])
    if not token or c.token != token or token.count(".") != 2:
        return todo("TODO 1: login() should keep and return the token")
    ok("TODO 1: login() keeps cleo's token; a wrong password is a UiError with the API's message")


attempt("login", check_login)


# 3 - TODO 2
def check_list():
    c = ApiClient()
    c.login("vera", PW["vera"])
    first = c.list_page(limit=10)
    if (first["total"], len(first["items"]), first["next_offset"]) != (EXPECTED["rows"], 10, 10):
        return todo(f"TODO 2: the first page should have 10 of {EXPECTED['rows']} items, next_offset 10")
    last = c.list_page(limit=10, offset=first["total"] - 5)
    if len(last["items"]) != 5 or last["next_offset"] is not None:
        return todo("TODO 2: pass offset: the last page should have 5 items")
    st = c.list_page(EXPECTED["filter_status"], limit=100)
    if st["total"] != EXPECTED["filter_count"]:
        return todo(f"TODO 2: pass status: {EXPECTED['filter_status']} should give {EXPECTED['filter_count']}")
    try:
        ApiClient().list_page()
        return todo("TODO 2: send the token: without it the API answers 401")
    except UiError:
        pass
    ok(f"TODO 2: list_page() sends the token, limit, offset and status ({EXPECTED['filter_count']} {EXPECTED['filter_status']})")


attempt("list_page", check_list)


# 4 - TODO 3
def check_errors():
    cleo, vera = ApiClient(), ApiClient()
    cleo.login("cleo", PW["cleo"])
    vera.login("vera", PW["vera"])
    expect = [
        (lambda: vera.create(NEW), "Your role can't do this. Ask a clerk."),
        (lambda: cleo.create({**NEW, ID: EXPECTED["first_id"]}), f"{EXPECTED['first_id']} already exists"),
        (lambda: cleo.create({**NEW, ID: EXPECTED["bad_id"], EXPECTED["num"]: -1}), None),
    ]
    for call, message in expect:
        try:
            call()
            return todo("TODO 3: an API error should become a UiError")
        except UiError as err:
            text = str(err)
            if message is not None and text != message:
                return todo(f"TODO 3: expected '{message}'; got '{text}'")
            if message is None and not (text.startswith(f"{ID}: ") and f"; {EXPECTED['num']}: " in text):
                return todo(f"TODO 3: a 422 should read '{ID}: ...; {EXPECTED['num']}: ...'; got '{text}'")
    weird = httpx.Response(502, text="Bad Gateway")
    if friendly_error(weird) != "Unexpected answer from the API (502)":
        return todo("TODO 3: an answer that isn't the error shape should say 'Unexpected answer from the API (502)'")
    ok("TODO 3: 403, 409, 422 and a non-JSON 502 each become one sentence a person can act on")


attempt("friendly_error", check_errors)


def app_test():
    return AppTest.from_file(str(UI), default_timeout=20)


def logged_in(user):
    at = app_test().run()
    if not [t for t in at.text_input if t.key == "username"]:
        raise NotImplementedError("TODO 4 first (the login form)")
    at.text_input(key="username").input(user)
    at.text_input(key="password").input(PW[user])
    at.button(key="login_submit").click().run()
    return at


# 5 - TODO 4
def check_login_screen():
    at = app_test().run()
    if at.exception:
        return todo(f"TODO 4: the app raised {at.exception[0].message}")
    if not [t for t in at.text_input if t.key == "username"]:
        return todo("TODO 4: a login form with a text_input key='username'")
    at.text_input(key="username").input("vera")
    at.text_input(key="password").input("wrong")
    at.button(key="login_submit").click().run()
    if "token" in at.session_state or not any("Wrong username or password" in e.value for e in at.error):
        return todo("TODO 4: a wrong password should show st.error and keep you on the login screen")
    at = logged_in("vera")
    if "token" not in at.session_state or at.session_state["user"] != "vera":
        return todo("TODO 4: a good login should put token and user in st.session_state")
    ok("TODO 4: the login form shows the API's error, and keeps the token in session_state on success")


attempt("login screen", check_login_screen)


# 6 - TODO 5
def check_list_screen():
    at = logged_in("vera")
    if at.exception:
        return todo(f"TODO 5: the app raised {at.exception[0].message}")
    if not at.dataframe:
        return todo("TODO 5: show the page with st.dataframe")
    first = list(at.dataframe[0].value[ID])
    if len(first) != 10 or not at.button(key="prev").disabled:
        return todo("TODO 5: the first page shows 10 rows and Previous is disabled")
    at.button(key="next").click().run()
    second = list(at.dataframe[0].value[ID])
    if at.session_state["offset"] != 10 or second == first:
        return todo("TODO 5: Next should move to offset 10 and show the next rows")
    at.selectbox(key="status").select(EXPECTED["filter_status"]).run()
    shown = set(at.dataframe[0].value["status"])
    if at.session_state["offset"] != 0 or shown != {EXPECTED["filter_status"]}:
        return todo("TODO 5: choosing a status should filter and go back to the first page")
    ok("TODO 5: the list shows 10 rows, Next moves on, the status filter resets to page one")


attempt("list screen", check_list_screen)


# 7 - TODO 6, and the browser door (CORS)
def check_create_screen():
    at = logged_in("vera")
    if any(b.key == "create_submit" for b in at.button):
        return todo("TODO 6: a viewer should not see the create form")
    at = logged_in("cleo")
    if not any(b.key == "create_submit" for b in at.button):
        return todo("TODO 6: a clerk should see the create form (key create_submit)")
    at.text_input(key="new_id").input(NEW[ID])
    at.text_input(key="new_party").input(NEW[EXPECTED["party"]])
    at.number_input(key="new_num").set_value(NEW[EXPECTED["num"]])
    at.button(key="create_submit").click().run()
    if not any(f"Created {NEW[ID]}" in s.value for s in at.success):
        return todo(f"TODO 6: creating {NEW[ID]} should show 'Created {NEW[ID]}'; errors: {[e.value for e in at.error]}")
    at.button(key="create_submit").click().run()
    if not any("already exists" in e.value for e in at.error):
        return todo("TODO 6: creating it again should show the API's 'already exists' error")
    pre = httpx.options(f"{URL}/api/v1/{EXPECTED['plural']}", headers={
        "Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET",
        "Access-Control-Request-Headers": "authorization"})
    if pre.headers.get("access-control-allow-origin") != "http://localhost:5173":
        return todo("CORS: copy the kit's main.py (the '# Module 16' lines) so browser apps on :5173 may call the API")
    ok(f"TODO 6: cleo creates {NEW[ID]} from the form, a duplicate shows the API's error, vera sees no form; CORS allows :5173")


attempt("create screen", check_create_screen)

server.should_exit = True
engine.dispose()
shutil.rmtree(scratch, ignore_errors=True)
print(f"\n{passed} of {total} checks passed.")
if passed == total:
    print("\nDone. Run the API and the UI side by side (README step 4) and try both users.")
sys.exit(0 if passed == total else 1)
