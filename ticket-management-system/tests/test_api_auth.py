"""Registration, login, logout, passwords and tokens (Module 15)."""
import jwt
import pytest

from app.api import security

LOGIN = "/api/v2/auth/login"
REGISTER = "/api/v2/auth/register"
NEW_USER = {"username": "nina", "email": "nina@example.com", "full_name": "Nina New", "password": "nina-pass-1"}


def login(client, username, password):
    return client.post(LOGIN, json={"username": username, "password": password})


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def test_login_returns_a_token_and_the_profile(client):
    r = login(client, "uma", "uma-pass-1")
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer" and body["expires_in"] == security.TOKEN_MINUTES * 60
    assert body["user"]["username"] == "uma" and body["user"]["role"] == "user"
    assert "password_hash" not in body["user"]
    assert client.get("/api/v2/auth/me", headers=bearer(body["access_token"])).json()["full_name"] == "Uma User"


def test_wrong_password_and_unknown_user_get_the_same_answer(client):
    wrong = login(client, "uma", "not-her-password-1")
    unknown = login(client, "nobody", "whatever-1")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json() == {"error": {"code": "unauthorized", "message": "Wrong username or password"}}
    assert wrong.headers["www-authenticate"] == "Bearer"


def test_too_many_failed_logins_get_429_with_retry_after(client):
    for _ in range(5):
        assert login(client, "sam", "bad-password-1").status_code == 401
    r = login(client, "sam", "sam-pass-1")          # even the right password waits now
    assert r.status_code == 429
    assert r.json()["error"]["code"] == "too_many_requests"
    assert int(r.headers["retry-after"]) > 0


def test_token_claims_are_exactly_the_course_four(client):
    token = login(client, "cleo", "cleo-pass-1").json()["access_token"]
    assert set(jwt.decode(token, options={"verify_signature": False})) == {"sub", "role", "iat", "exp"}


@pytest.mark.parametrize("token, message", [
    (None, "Not logged in"),
    ("not-a-token", "Invalid token"),
    (jwt.encode({"sub": "admin", "role": "admin", "iat": 1, "exp": 4102444800}, "forged-" * 6, algorithm="HS256"),
     "Invalid token"),
])
def test_missing_or_forged_tokens_get_401(client, token, message):
    headers = bearer(token) if token else {}
    r = client.get("/api/v2/dashboard", headers=headers)
    assert r.status_code == 401
    assert r.json()["error"]["message"] == message


def test_expired_token_gets_401(client):
    token = security.create_access_token({"username": "uma", "role": "user"}, minutes=-1)
    assert client.get("/api/v2/auth/me", headers=bearer(token)).json()["error"]["message"] == "Token expired"


def test_register_creates_a_requester_and_signs_in(client):
    r = client.post(REGISTER, json={**NEW_USER, "username": " Nina "})
    assert r.status_code == 201
    assert r.json()["user"]["username"] == "nina" and r.json()["user"]["role"] == "user"
    assert login(client, "nina", "nina-pass-1").status_code == 200


@pytest.mark.parametrize("changes, status", [
    ({"username": "uma"}, 409),                          # taken
    ({"username": "admin"}, 409),                        # reserved for a bootstrap account
    ({"email": "uma@example.com"}, 409),                 # email taken
    ({"password": "short1"}, 422),                       # too short
    ({"password": "onlyletters"}, 422),                  # no digit
    ({"username": "x"}, 422),                            # too short
    ({"email": "not-an-email"}, 422),
    ({"role": "admin"}, 422),                            # unknown field: cannot pick your own role
])
def test_register_refuses_bad_or_taken_details(client, changes, status):
    r = client.post(REGISTER, json={**NEW_USER, **changes})
    assert r.status_code == status


def test_register_can_be_turned_off(client, monkeypatch):
    monkeypatch.setenv("ALLOW_REGISTRATION", "false")
    assert client.post(REGISTER, json=NEW_USER).status_code == 403


def test_logout_revokes_earlier_tokens(client):
    token = login(client, "uma", "uma-pass-1").json()["access_token"]
    assert client.post("/api/v2/auth/logout", headers=bearer(token)).status_code == 204
    r = client.get("/api/v2/auth/me", headers=bearer(token))
    assert r.status_code == 401 and "revoked" in r.json()["error"]["message"]
    fresh = login(client, "uma", "uma-pass-1").json()["access_token"]
    assert client.get("/api/v2/auth/me", headers=bearer(fresh)).status_code == 200


def test_change_password(client):
    old = login(client, "uma", "uma-pass-1").json()["access_token"]
    wrong = client.post("/api/v2/auth/me/password", headers=bearer(old),
                        json={"current_password": "nope-123", "new_password": "uma-pass-2"})
    assert wrong.status_code == 400
    r = client.post("/api/v2/auth/me/password", headers=bearer(old),
                    json={"current_password": "uma-pass-1", "new_password": "uma-pass-2"})
    assert r.status_code == 200
    assert client.get("/api/v2/auth/me", headers=bearer(old)).status_code == 401
    assert client.get("/api/v2/auth/me", headers=bearer(r.json()["access_token"])).status_code == 200
    assert login(client, "uma", "uma-pass-1").status_code == 401
    assert login(client, "uma", "uma-pass-2").status_code == 200


def test_update_profile(client, as_user):
    r = client.patch("/api/v2/auth/me", headers=as_user("uma"), json={"full_name": "Uma Updated"})
    assert r.status_code == 200 and r.json()["full_name"] == "Uma Updated"
    taken = client.patch("/api/v2/auth/me", headers=as_user("uma"), json={"email": "cleo@example.com"})
    assert taken.status_code == 409
    assert client.patch("/api/v2/auth/me", headers=as_user("uma"), json={"role": "admin"}).status_code == 422


def test_deactivated_account_cannot_log_in_or_use_old_tokens(client, as_user, user_id):
    token = as_user("uma")
    r = client.patch(f"/api/v2/users/{user_id('uma')}", headers=as_user("admin"), json={"is_active": False})
    assert r.status_code == 200
    assert client.get("/api/v2/auth/me", headers=token).status_code == 401
    assert login(client, "uma", "uma-pass-1").status_code == 403


def test_oauth2_form_login_for_docs(client):
    r = client.post("/token", data={"username": "vera", "password": "vera-pass-1"})
    assert r.status_code == 200 and r.json()["token_type"] == "bearer"


def test_bootstrap_account_is_created_on_first_login(engine, client):
    from sqlalchemy import delete

    from app.schema import users
    with engine.begin() as conn:
        conn.execute(delete(users).where(users.c.username == "vera"))
    assert login(client, "vera", "vera-pass-1").json()["user"]["role"] == "viewer"


def test_training_logins_stop_once_the_team_has_its_own_accounts(engine, client):
    """A renamed training account does not come back when someone uses its old training password."""
    from sqlalchemy import func, select, update

    from app.schema import users
    with engine.begin() as conn:
        conn.execute(update(users).where(users.c.username == "vera").values(username="pranjal", full_name="Pranjal Kumar"))
    assert login(client, "vera", "vera-pass-1").status_code == 401
    assert client.post("/token", data={"username": "vera", "password": "vera-pass-1"}).status_code == 401
    with engine.connect() as conn:
        assert conn.execute(select(func.count()).select_from(users).where(users.c.username == "vera")).scalar() == 0
    assert login(client, "pranjal", "vera-pass-1").status_code == 200    # the renamed account signs in
    assert login(client, "uma", "uma-pass-1").status_code == 200         # and so do the others in the database
