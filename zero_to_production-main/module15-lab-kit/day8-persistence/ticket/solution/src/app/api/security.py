"""Who is calling, and what may they do? Passwords, tokens (JWT) and roles.

Users live in config/users.json with salted password hashes, never the passwords themselves.
Add one:  uv run python -m app.api.security add <username> <role>      (it asks for the password)
The token signing secret comes from the JWT_SECRET environment variable (.env), never from the code.
"""
import getpass
import hashlib
import hmac
import json
import os
import secrets
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer

from app.config import load_dotenv

USERS_FILE = Path("config/users.json")
ROLES = {"viewer": 1, "clerk": 2}          # a clerk can do everything a viewer can, and more
TOKEN_MINUTES = 30
ALGORITHM = "HS256"
ITERATIONS = 200_000
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token", auto_error=False)


# ---------------------------------------------------------------- passwords (given)

def hash_password(password: str, salt: str | None = None) -> str:
    """'pbkdf2_sha256$<iterations>$<salt>$<hash>': slow on purpose, salted so equal passwords differ."""
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), ITERATIONS).hex()
    return f"pbkdf2_sha256${ITERATIONS}${salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    _, iterations, salt, digest = stored.split("$")
    check = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(iterations)).hex()
    return hmac.compare_digest(check, digest)          # same time whatever the answer


def load_users(path: Path = USERS_FILE) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def authenticate(username: str, password: str) -> dict | None:
    """The user record if the password is right, else None (the same answer for an unknown user)."""
    user = load_users().get(username)
    if user is None or not verify_password(password, user["password_hash"]):
        return None
    return {"username": username, "role": user["role"]}


# ---------------------------------------------------------------- tokens (given)

def secret() -> str:
    load_dotenv()
    value = os.environ.get("JWT_SECRET", "")
    if len(value) < 32:
        raise RuntimeError("JWT_SECRET is not set (or shorter than 32 characters). Put one in .env: "
                           "JWT_SECRET=$(python -c 'import secrets; print(secrets.token_hex(32))')")
    return value


def create_access_token(user: dict, minutes: int = TOKEN_MINUTES) -> str:
    """A signed token that says who the user is and what role they have, valid for a short time."""
    now = datetime.now(timezone.utc)
    claims = {"sub": user["username"], "role": user["role"], "iat": now, "exp": now + timedelta(minutes=minutes)}
    return jwt.encode(claims, secret(), algorithm=ALGORITHM)


def unauthorized(message: str) -> HTTPException:
    return HTTPException(status_code=401, detail=message, headers={"WWW-Authenticate": "Bearer"})


# ---------------------------------------------------------------- who is calling? what may they do?

def current_user(token: str | None = Depends(oauth2_scheme)) -> dict:
    """The user the bearer token belongs to; 401 if there is no valid token."""
    # TODO 4 (Day 9): if token is None: raise unauthorized("Not logged in").
    #   claims = jwt.decode(token, secret(), algorithms=[ALGORITHM]) - PyJWT checks the signature and
    #   the expiry. Catch jwt.ExpiredSignatureError -> unauthorized("Token expired"), and
    #   jwt.InvalidTokenError -> unauthorized("Invalid token"). Return {"username": claims["sub"],
    #   "role": claims["role"]}.
    if token is None:
        raise unauthorized("Not logged in")
    try:
        claims = jwt.decode(token, secret(), algorithms=[ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise unauthorized("Token expired") from None
    except jwt.InvalidTokenError:
        raise unauthorized("Invalid token") from None
    return {"username": claims["sub"], "role": claims["role"]}


def require_role(role: str):
    """A dependency for an endpoint: the caller must be logged in with at least this role."""
    def check(user: dict = Depends(current_user)) -> dict:
        # TODO 5 (Day 9): if ROLES.get(user["role"], 0) < ROLES[role]:
        #   raise HTTPException(status_code=403, detail=f"Needs the {role} role").  Return user.
        if ROLES.get(user["role"], 0) < ROLES[role]:
            raise HTTPException(status_code=403, detail=f"Needs the {role} role")
        return user
    return check


def main(argv: list[str]) -> int:
    if len(argv) != 3 or argv[0] != "add" or argv[2] not in ROLES:
        print(f"usage: uv run python -m app.api.security add <username> <{'|'.join(ROLES)}>")
        return 2
    users = load_users()
    password = getpass.getpass(f"Password for {argv[1]}: ")
    users[argv[1]] = {"role": argv[2], "password_hash": hash_password(password)}
    USERS_FILE.parent.mkdir(exist_ok=True)
    USERS_FILE.write_text(json.dumps(users, indent=2), encoding="utf-8")
    print(f"saved {argv[1]} ({argv[2]}) to {USERS_FILE}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
