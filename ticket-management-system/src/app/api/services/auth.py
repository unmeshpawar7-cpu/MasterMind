"""Logging in, registering, logging out and changing passwords."""
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.api import security
from app.api.errors import AppError
from app.api.repositories import users as users_repo
from app.api.services.login_limiter import LoginLimiter
from app.config import get_settings
from app.schema import users


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


class AuthService:
    def __init__(self, engine: Engine, limiter: LoginLimiter, client: str = ""):
        self.engine = engine
        self.limiter = limiter
        self.client = client            # the caller's network address

    def login(self, username: str, password: str) -> dict:
        """The account if the password is right. A bootstrap account is copied into the database first."""
        username = username.strip().lower()
        if "\x00" in username:      # no account can have it, and PostgreSQL refuses to look for it
            raise security.unauthorized("Wrong username or password")
        self._claim(username)
        account = self._check_password(username, password)
        if account is None:
            raise security.unauthorized("Wrong username or password")
        self.limiter.reset(username, self.client)
        if not account["is_active"]:
            raise AppError(403, "This account is deactivated")
        return account

    def _claim(self, key: str, message: str = "Too many failed logins; try again later") -> None:
        """Count one attempt as a failure until the password proves right; 429 when there were too many."""
        wait = self.limiter.claim(key, self.client)
        if wait:
            raise AppError(429, message, headers={"Retry-After": str(wait)})

    def _check_password(self, username: str, password: str) -> dict | None:
        with self.engine.connect() as conn:
            account = users_repo.get_by_username(conn, username)
        if account is not None:
            return account if security.verify_password(password, account["password_hash"]) else None
        if not bootstrap_login_allowed() or not only_training_accounts(self.engine):
            security.verify_password(password, security.DUMMY_HASH)   # same time as a real check
            return None
        if security.authenticate(username, password) is None:   # also hides whether the name exists
            return None
        return provision_bootstrap_account(self.engine, username)

    def register(self, *, username: str, email: str, full_name: str, password: str) -> dict:
        """A new requester account (role user)."""
        if username in security.load_users():
            raise AppError(409, f"The username {username} is taken")   # reserved for a bootstrap account
        try:
            with self.engine.begin() as conn:
                if users_repo.get_by_username(conn, username) is not None:
                    raise AppError(409, f"The username {username} is taken")
                if users_repo.email_in_use(conn, email):
                    raise AppError(409, "That email address is already registered")
                return users_repo.create(conn, username=username, email=email, full_name=full_name,
                                         role="user", password_hash=security.hash_password(password))
        except IntegrityError:
            raise AppError(409, "That username or email address is already registered") from None

    def logout(self, user_id: int) -> None:
        """Revoke every token issued to this account until now."""
        with self.engine.begin() as conn:
            users_repo.update_fields(conn, user_id, {"tokens_valid_after": now_utc()})

    def change_password(self, user_id: int, current_password: str, new_password: str) -> dict:
        key = f"password:{user_id}"           # no username holds a colon, so this never counts as a login
        self._claim(key, "Too many wrong passwords; try again later")
        with self.engine.begin() as conn:
            account = users_repo.get_by_id(conn, user_id)
            if account is None or not security.verify_password(current_password, account["password_hash"]):
                raise AppError(400, "The current password is not correct")
            self.limiter.reset(key, self.client)
            if current_password == new_password:
                raise AppError(400, "The new password must be different from the current one")
            users_repo.update_fields(conn, user_id, {"password_hash": security.hash_password(new_password),
                                                     "tokens_valid_after": now_utc()})
            return users_repo.get_by_id(conn, user_id)


def bootstrap_login_allowed() -> bool:
    """Outside production, a config/users.json account can sign in before the seed has run.

    In production (APP_ENV=prod) only accounts already in the database can sign in, so the training
    passwords in config/users.json never open a deployment where the seed was not run.
    """
    return not get_settings()["production"]


def only_training_accounts(engine: Engine) -> bool:
    """True while every account in the database comes from config/users.json, or there are none yet.

    Once a team has accounts of its own (added, or training accounts renamed), the training passwords no
    longer open new accounts, so a renamed or removed training account does not come back.
    """
    training = list(security.load_users())
    try:
        with engine.connect() as conn:
            others = conn.execute(select(func.count()).select_from(users)
                                  .where(users.c.username.not_in(training))).scalar()
    except SQLAlchemyError:   # no users table yet: nothing of the team's to protect
        return True
    return others == 0


def provision_bootstrap_account(engine: Engine, username: str) -> dict | None:
    """Copy one account from config/users.json into the database (the database copy wins afterwards)."""
    entry = security.load_users().get(username)
    if entry is None:
        return None
    try:
        with engine.begin() as conn:
            existing = users_repo.get_by_username(conn, username)
            if existing is not None:
                return existing
            email = entry.get("email")
            if email and users_repo.email_in_use(conn, email):
                email = None
            return users_repo.create(conn, username=username, full_name=entry.get("full_name") or username,
                                     role=entry["role"], password_hash=entry["password_hash"], email=email)
    except IntegrityError:   # created at the same moment by another request
        with engine.connect() as conn:
            return users_repo.get_by_username(conn, username)
