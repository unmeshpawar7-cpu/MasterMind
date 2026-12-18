"""User administration and categories (admins)."""
import pytest

USERS = "/api/v2/users"
CATEGORIES = "/api/v2/categories"


@pytest.mark.parametrize("username, status", [("admin", 200), ("cleo", 403), ("vera", 403), ("uma", 403)])
def test_only_admins_manage_users(client, as_user, username, status):
    assert client.get(USERS, headers=as_user(username)).status_code == status


def test_list_search_and_filter_users(client, as_user):
    admin = as_user("admin")
    everyone = client.get(USERS, headers=admin).json()
    assert everyone["total"] == 5 and [u["username"] for u in everyone["items"]] == sorted(u["username"] for u in everyone["items"])
    assert all("password_hash" not in u for u in everyone["items"])
    assert [u["username"] for u in client.get(USERS, headers=admin, params={"q": "support"}).json()["items"]] == ["sam"]
    assert {u["username"] for u in client.get(USERS, headers=admin, params={"role": "clerk"}).json()["items"]} == {"cleo", "sam"}


def test_admin_creates_a_user_who_can_log_in(client, as_user):
    r = client.post(USERS, headers=as_user("admin"),
                    json={"username": "ian", "full_name": "Ian Agent", "role": "clerk", "password": "ian-pass-1"})
    assert r.status_code == 201 and r.headers["location"] == f"{USERS}/{r.json()['user_id']}"
    assert r.json()["email"] is None
    login = client.post("/api/v2/auth/login", json={"username": "ian", "password": "ian-pass-1"})
    assert login.json()["user"]["role"] == "clerk"
    assert client.post(USERS, headers=as_user("admin"),
                       json={"username": "ian", "full_name": "Ian Again", "password": "ian-pass-1"}).status_code == 409


def test_a_role_change_applies_at_once_and_signs_the_user_out(client, as_user, user_id):
    old_token = as_user("vera")
    r = client.patch(f"{USERS}/{user_id('vera')}", headers=as_user("admin"), json={"role": "clerk"})
    assert r.status_code == 200 and r.json()["role"] == "clerk"
    assert client.get("/api/v2/tickets", headers=old_token).status_code == 401
    assert client.post("/api/v2/tickets/T-101/assign", headers=as_user("vera"),
                       json={"assignee_id": user_id("vera")}).status_code == 200


def test_admin_cannot_lock_themselves_out(client, as_user, user_id):
    me = f"{USERS}/{user_id('admin')}"
    assert client.patch(me, headers=as_user("admin"), json={"role": "user"}).status_code == 409
    assert client.patch(me, headers=as_user("admin"), json={"is_active": False}).status_code == 409
    assert client.patch(me, headers=as_user("admin"), json={"full_name": "Ada A."}).status_code == 200


def test_admin_resets_a_password(client, as_user, user_id):
    r = client.patch(f"{USERS}/{user_id('sam')}", headers=as_user("admin"), json={"password": "new-sam-pass-9"})
    assert r.status_code == 200
    assert client.post("/api/v2/auth/login", json={"username": "sam", "password": "new-sam-pass-9"}).status_code == 200


def test_user_patch_rules(client, as_user, user_id):
    admin = as_user("admin")
    assert client.patch(f"{USERS}/{user_id('sam')}", headers=admin, json={}).status_code == 400
    assert client.patch(f"{USERS}/9999", headers=admin, json={"full_name": "Ghost"}).status_code == 404
    assert client.patch(f"{USERS}/{user_id('sam')}", headers=admin, json={"role": "boss"}).status_code == 422
    assert client.patch(f"{USERS}/{user_id('sam')}", headers=admin, json={"email": "cleo@example.com"}).status_code == 409
    assert client.patch(f"{USERS}/{user_id('sam')}", headers=admin, json={"email": None}).json()["email"] is None


def test_assignable_people_are_active_agents_and_admins(client, as_user, user_id):
    names = [a["username"] for a in client.get(f"{USERS}/assignable", headers=as_user("cleo")).json()]
    assert sorted(names) == ["admin", "cleo", "sam"]
    client.patch(f"{USERS}/{user_id('sam')}", headers=as_user("admin"), json={"is_active": False})
    assert "sam" not in [a["username"] for a in client.get(f"{USERS}/assignable", headers=as_user("cleo")).json()]
    assert client.get(f"{USERS}/assignable", headers=as_user("vera")).status_code == 403


def test_categories_lifecycle(client, as_user):
    admin = as_user("admin")
    assert len(client.get(CATEGORIES, headers=as_user("uma")).json()) == 6
    assert client.post(CATEGORIES, headers=as_user("cleo"), json={"name": "Facilities"}).status_code == 403
    created = client.post(CATEGORIES, headers=admin, json={"name": "Facilities", "description": "Rooms"})
    assert created.status_code == 201
    category_id = created.json()["category_id"]
    assert client.post(CATEGORIES, headers=admin, json={"name": "facilities"}).status_code == 409
    renamed = client.patch(f"{CATEGORIES}/{category_id}", headers=admin, json={"name": "Buildings"})
    assert renamed.json()["name"] == "Buildings"
    client.patch(f"{CATEGORIES}/{category_id}", headers=admin, json={"is_active": False})
    assert "Buildings" not in [c["name"] for c in client.get(CATEGORIES, headers=admin).json()]
    assert "Buildings" in [c["name"] for c in client.get(CATEGORIES, headers=admin, params={"include_inactive": True}).json()]
    assert client.delete(f"{CATEGORIES}/{category_id}", headers=admin).status_code == 204
    assert client.delete(f"{CATEGORIES}/{category_id}", headers=admin).status_code == 404


def test_a_category_in_use_cannot_be_deleted(client, as_user):
    used = next(c for c in client.get(CATEGORIES, headers=as_user("admin")).json() if c["ticket_count"])
    r = client.delete(f"{CATEGORIES}/{used['category_id']}", headers=as_user("admin"))
    assert r.status_code == 409 and "deactivate" in r.json()["error"]["message"]
