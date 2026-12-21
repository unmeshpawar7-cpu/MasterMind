"""The Ticket triage screens, in Streamlit, on top of the v1 API.

Run from the repository root (README step 4: the API in the background, then the UI):
    export PYTHONPATH=src
    uv run uvicorn app.api.main:app --port 8000 > /dev/null 2>&1 &
    uv run streamlit run ui/streamlit_app.py --server.headless true     -> http://localhost:8501
Streamlit runs this whole file again after every click; st.session_state keeps what must survive.
"""
from datetime import date

import streamlit as st

from app.ui.client import ApiClient, UiError, role_from_token

ID, PARTY, NUM, DATE = "ticket_id", "customer", "estimate_hours", "opened_on"
STATUSES = ["new", "in_progress", "resolved"]
PAGE = 10

st.set_page_config(page_title="Ticket triage", layout="wide")


def api() -> ApiClient:
    return ApiClient(token=st.session_state.get("token"))


def reset_offset():
    st.session_state.offset = 0


def login_view():
    """Workflow step 1: log in. On success keep the token and user in session_state, then rerun."""
    st.title("Ticket triage")
    # TODO 4 (Day 10): inside `with st.form("login"):` add
    #   st.text_input("Username", key="username"), st.text_input("Password", type="password", key="password")
    #   and submitted = st.form_submit_button("Log in", key="login_submit").
    #   After the form, if submitted: try token = ApiClient().login(username, password);
    #   st.session_state.token = token; st.session_state.user = username; st.rerun()
    #   except UiError as error: st.error(str(error))
    with st.form("login"):
        username = st.text_input("Username", key="username")
        password = st.text_input("Password", type="password", key="password")
        submitted = st.form_submit_button("Log in", key="login_submit")
    if submitted:
        try:
            st.session_state.token = ApiClient().login(username, password)
            st.session_state.user = username
            st.rerun()
        except UiError as error:
            st.error(str(error))


def list_view():
    """Workflow step 2: browse a page at a time, filter by status."""
    # TODO 5 (Day 10): status = st.selectbox("Status", ["all"] + STATUSES, key="status", on_change=reset_offset)
    #   offset = st.session_state.get("offset", 0)
    #   page = api().list_page(None if status == "all" else status, limit=PAGE, offset=offset)
    #   st.dataframe(page["items"], hide_index=True, key="table")
    #   st.caption(f"{offset + 1}-{offset + len(page['items'])} of {page['total']}") (or "Nothing found" when empty)
    #   Two columns: a "Previous" button (key="prev", disabled when offset == 0) sets offset to
    #   max(0, offset - PAGE); a "Next" button (key="next", disabled when page["next_offset"] is None)
    #   sets offset to page["next_offset"]. After a click: st.rerun().
    status = st.selectbox("Status", ["all"] + STATUSES, key="status", on_change=reset_offset)
    offset = st.session_state.get("offset", 0)
    page = api().list_page(None if status == "all" else status, limit=PAGE, offset=offset)
    st.dataframe(page["items"], hide_index=True, key="table")
    if page["items"]:
        st.caption(f"{offset + 1}-{offset + len(page['items'])} of {page['total']}")
    else:
        st.caption("Nothing found")
    previous, following = st.columns(2)
    if previous.button("Previous", key="prev", disabled=offset == 0):
        st.session_state.offset = max(0, offset - PAGE)
        st.rerun()
    if following.button("Next", key="next", disabled=page["next_offset"] is None):
        st.session_state.offset = page["next_offset"]
        st.rerun()


def create_view(role: str):
    """Workflow step 3: create one. Only clerks (and admins) see the form; the API checks again anyway."""
    if role not in ("clerk", "admin"):
        st.info("Only clerks can create tickets.")
        return
    # TODO 6 (Day 10): inside `with st.form("create"):` four inputs with keys "new_id", "new_party",
    #   "new_num" (st.number_input, min_value=0) and "new_date" (st.date_input), a status selectbox
    #   (key "new_status", STATUSES) and st.form_submit_button("Create", key="create_submit").
    #   On submit: try row = api().create({ID: ..., PARTY: ..., NUM: ..., DATE: the date's .isoformat(),
    #   "status": ...}); st.success(f"Created {row[ID]}") except UiError as error: st.error(str(error))
    with st.form("create"):
        new_id = st.text_input("ticket_id", key="new_id", placeholder="T-131")
        new_party = st.text_input("customer", key="new_party")
        new_num = st.number_input("estimate_hours", min_value=0.0, key="new_num")
        new_date = st.date_input("opened_on", value=date(2027, 1, 15), key="new_date")
        new_status = st.selectbox("status", STATUSES, key="new_status")
        submitted = st.form_submit_button("Create", key="create_submit")
    if submitted:
        try:
            row = api().create({ID: new_id, PARTY: new_party, NUM: new_num,
                                DATE: new_date.isoformat(), "status": new_status})
            st.success(f"Created {row[ID]}")
        except UiError as error:
            st.error(str(error))


def main():
    if "token" not in st.session_state:
        login_view()
        return
    role = role_from_token(st.session_state.token)
    with st.sidebar:
        st.write(f"Logged in as **{st.session_state.user}** ({role})")
        if st.button("Log out", key="logout"):
            st.session_state.clear()
            st.rerun()
    st.title("Ticket triage")
    browse, create = st.tabs(["Browse", "Create"])
    try:
        with browse:
            list_view()
        with create:
            create_view(role)
    except UiError as error:               # for example an expired token: back to the login screen
        st.session_state.pop("token", None)
        st.error(f"{error} Please log in again.")


main()
