"""Small pieces with big consequences: passwords, the login limiter, LIKE escaping, permissions, middleware."""
import pytest

from app.api import permissions
from app.api.repositories.common import like_pattern
from app.api.security import ROLES, has_role, hash_password, verify_password
from app.api.services.login_limiter import LoginLimiter


def test_passwords_are_salted_and_verified():
    first, second = hash_password("same-pass-1"), hash_password("same-pass-1")
    assert first != second and first.startswith("pbkdf2_sha256$200000$")
    assert verify_password("same-pass-1", first) and not verify_password("other-pass-1", first)


def test_role_ladder():
    assert list(ROLES) == ["user", "viewer", "clerk", "admin"]
    assert has_role({"role": "admin"}, "clerk") and not has_role({"role": "viewer"}, "clerk")
    assert not has_role({"role": "intruder"}, "user")


def test_login_limiter_blocks_then_releases():
    now = [1000.0]
    limiter = LoginLimiter(max_failures=3, window_seconds=60, clock=lambda: now[0])
    for _ in range(3):
        assert limiter.retry_after("Uma") == 0
        limiter.record_failure("uma")
    assert limiter.retry_after("UMA") == 60
    now[0] += 59.5
    assert limiter.retry_after("uma") == 1
    now[0] += 1
    assert limiter.retry_after("uma") == 0
    limiter.record_failure("uma")
    limiter.reset("uma")
    assert limiter.retry_after("uma") == 0


@pytest.mark.parametrize("text, pattern", [("VPN", "%vpn%"), ("50%", "%50\\%%"), ("a_b", "%a\\_b%"), ("c:\\x", "%c:\\\\x%")])
def test_like_pattern_escapes_wildcards(text, pattern):
    assert like_pattern(text) == pattern


def test_permissions_for_each_role():
    reporter = {"user_id": 5, "role": "user"}
    stranger = {"user_id": 6, "role": "user"}
    viewer = {"user_id": 7, "role": "viewer"}
    agent = {"user_id": 8, "role": "clerk"}
    ticket = {"reporter_id": 5, "status": "new"}
    assert permissions.can_view(reporter, ticket) and not permissions.can_view(stranger, ticket)
    assert permissions.can_view(viewer, ticket) and not permissions.can_comment(viewer, ticket)
    assert permissions.editable_fields(reporter, ticket) == permissions.REPORTER_FIELDS
    assert permissions.editable_fields(reporter, {**ticket, "status": "closed"}) == frozenset()
    assert permissions.editable_fields(agent, ticket) == permissions.AGENT_FIELDS
    assert not permissions.can_view(stranger, {"reporter_id": None, "status": "new"})


def test_errors_and_security_headers(client):
    r = client.get("/no/such/path")
    assert r.status_code == 404 and r.json() == {"error": {"code": "not_found", "message": "Not Found"}}
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["x-frame-options"] == "DENY"
    assert r.headers["x-request-id"]
    assert client.get("/health", headers={"X-Request-ID": "abc123"}).headers["x-request-id"] == "abc123"


def test_unexpected_errors_hide_details(engine):
    from fastapi.testclient import TestClient

    from app.api.main import create_app
    app = create_app(engine=engine)

    @app.get("/boom")
    def boom():
        raise RuntimeError("secret internals")

    r = TestClient(app, raise_server_exceptions=False).get("/boom")
    assert r.status_code == 500
    assert r.json()["error"]["code"] == "internal_error" and "secret" not in r.text


def test_claim_counts_before_the_check_and_forgets_idle_names():
    now = [0.0]
    limiter = LoginLimiter(max_failures=2, window_seconds=60, clock=lambda: now[0])
    assert limiter.claim("ann") == 0 and limiter.claim("ann") == 0
    assert limiter.claim("ann") == 60          # the third parallel guess is refused, not checked
    limiter.reset("ann")
    assert limiter.claim("ann") == 0
    limiter.retry_after("nobody")
    now[0] = 61
    limiter.retry_after("ann")
    assert limiter._failures == {}             # nothing kept for names without recent failures


def test_bootstrap_accounts_cannot_sign_in_in_production(engine, monkeypatch):
    from app.api.services.auth import AuthService
    from app.api.services.login_limiter import LoginLimiter as Limiter
    from app.schema import users
    from sqlalchemy import delete
    with engine.begin() as conn:
        conn.execute(delete(users).where(users.c.username == "vera"))
    monkeypatch.setenv("APP_ENV", "prod")
    with pytest.raises(Exception) as refused:
        AuthService(engine, Limiter()).login("vera", "vera-pass-1")
    assert getattr(refused.value, "status_code", None) == 401
    monkeypatch.setenv("APP_ENV", "dev")
    assert AuthService(engine, Limiter()).login("vera", "vera-pass-1")["username"] == "vera"
