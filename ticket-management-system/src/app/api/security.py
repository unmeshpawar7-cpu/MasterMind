"""Who is calling, and what may they do? Passwords, tokens (JWT) and roles (Module 15).

Accounts live in the database (users table). config/users.json holds the bootstrap accounts with
salted password hashes, never the passwords themselves; each is copied into the database by
`python -m app.seed` or on its first login.
Add a bootstrap account:  uv run python -m app.api.security add <username> <role>   (asks for the password)
The token signing secret comes from the JWT_SECRET environment variable (.env), never from the code.
"""
import getpass
import hashlib
import hmac
import json
import secrets
import sys
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer

from app.config import get_settings, load_dotenv
from app.settings import read_secret

USERS_FILE = Path("config/users.json")
# The role ladder: each role can do everything the roles below it can, and more.
#   user   - a requester: raises tickets and follows their own
#   viewer - reads every ticket (the course's read-only role)
#   clerk  - a support agent: works on every ticket, can be assigned
#   admin  - manages users and categories, deletes tickets (Module 15 stretch task)
ROLES = {"user": 1, "viewer": 2, "clerk": 3, "admin": 4}
TOKEN_MINUTES = get_settings()["token_minutes"]
ALGORITHM = "HS256"
ITERATIONS = 200_000
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token", auto_error=False)


# ---------------------------------------------------------------- passwords

def hash_password(password: str, salt: str | None = None) -> str:
    """'pbkdf2_sha256$<iterations>$<salt>$<hash>': slow on purpose, salted so equal passwords differ."""
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), ITERATIONS).hex()
    return f"pbkdf2_sha256${ITERATIONS}${salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    _, iterations, salt, digest = stored.split("$")
    check = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(iterations)).hex()
    return hmac.compare_digest(check, digest)          # same time whatever the answer


# Checked when the username is unknown, so a wrong name takes as long as a wrong password (OWASP A07).
DUMMY_HASH = hash_password(secrets.token_hex(16))


def load_users(path: Path = USERS_FILE) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def authenticate(username: str, password: str) -> dict | None:
    """The bootstrap account from config/users.json if the password is right, else None."""
    user = load_users().get(username)
    if user is None:
        verify_password(password, DUMMY_HASH)
        return None
    if not verify_password(password, user["password_hash"]):
        return None
    return {"username": username, "role": user["role"]}


# ---------------------------------------------------------------- tokens

def secret() -> str:
    load_dotenv()
    value = read_secret("JWT_SECRET", "") or ""   # Module 27: JWT_SECRET_FILE, or JWT_SECRET
    if len(value) < 32:
        raise RuntimeError("JWT_SECRET is not set (or shorter than 32 characters). Put one in .env: "
                           "JWT_SECRET=$(python -c 'import secrets; print(secrets.token_hex(32))')")
    return value


def create_access_token(user: dict, minutes: int = TOKEN_MINUTES) -> str:
    """A signed token that says who the user is and what role they have, valid for a short time.

    iat keeps its fractions of a second, so a logout revokes exactly the tokens issued before it.
    """
    now = datetime.now(timezone.utc)
    claims = {"sub": user["username"], "role": user["role"], "iat": now.timestamp(),
              "exp": now + timedelta(minutes=minutes)}
    return jwt.encode(claims, secret(), algorithm=ALGORITHM)


def unauthorized(message: str) -> HTTPException:
    return HTTPException(status_code=401, detail=message, headers={"WWW-Authenticate": "Bearer"})


def decode_token(token: str) -> dict:
    """The token's claims; 401 if it is expired, forged or malformed."""
    try:
        return jwt.decode(token, secret(), algorithms=[ALGORITHM], options={"require": ["sub", "iat", "exp"]})
    except jwt.ExpiredSignatureError:
        raise unauthorized("Token expired") from None
    except jwt.InvalidTokenError:
        raise unauthorized("Invalid token") from None


def as_utc(moment: datetime) -> datetime:
    """SQLite gives back datetimes without a time zone; every stored time is UTC."""
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


# ---------------------------------------------------------------- who is calling? what may they do?

AccountLookup = Callable[[str], dict | None]


def current_user(request: Request, token: str | None = Depends(oauth2_scheme)) -> dict:
    """The user the bearer token belongs to; 401 if there is no valid token.

    When the app has an account lookup (the users table), the account must still exist and be active,
    the token must be newer than the last logout, and the role comes from the database, so a changed
    role takes effect at once (OWASP A01).
    """
    if token is None:
        raise unauthorized("Not logged in")
    claims = decode_token(token)
    lookup: AccountLookup | None = getattr(request.app.state, "account_lookup", None)
    if lookup is None:
        return {"username": claims["sub"], "role": claims["role"]}
    account = lookup(claims["sub"])
    if account is None or not account["is_active"]:
        raise unauthorized("Account not found or deactivated")
    valid_after = account.get("tokens_valid_after")
    if valid_after is not None and float(claims["iat"]) < as_utc(valid_after).timestamp():
        raise unauthorized("Token revoked; please log in again")
    return {"username": account["username"], "role": account["role"], "user_id": account["user_id"],
            "full_name": account["full_name"]}


def has_role(user: dict, role: str) -> bool:
    return ROLES.get(user["role"], 0) >= ROLES[role]


def require_role(role: str):
    """A dependency for an endpoint: the caller must be logged in with at least this role."""
    def check(user: dict = Depends(current_user)) -> dict:
        if not has_role(user, role):
            raise HTTPException(status_code=403, detail=f"Needs the {role} role")
        return user
    return check


def main(argv: list[str]) -> int:
    if len(argv) != 3 or argv[0] != "add" or argv[2] not in ROLES:
        print(f"usage: uv run python -m app.api.security add <username> <{'|'.join(ROLES)}>")
        return 2
    users = load_users()
    password = getpass.getpass(f"Password for {argv[1]}: ")
    users[argv[1]] = {**users.get(argv[1], {}), "role": argv[2], "password_hash": hash_password(password)}
    USERS_FILE.parent.mkdir(exist_ok=True)
    USERS_FILE.write_text(json.dumps(users, indent=2), encoding="utf-8")
    print(f"saved {argv[1]} ({argv[2]}) to {USERS_FILE}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
