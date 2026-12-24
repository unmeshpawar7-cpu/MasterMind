"""Profiles and user administration."""
from sqlalchemy.engine import Engine

from app.api import security
from app.api.errors import AppError, conflict, not_found
from app.api.repositories import users as users_repo
from app.api.services.auth import now_utc

TAKEN = "That username or email address is already registered"


class UserService:
    def __init__(self, engine: Engine):
        self.engine = engine

    def get(self, user_id: int) -> dict:
        with self.engine.connect() as conn:
            account = users_repo.get_by_id(conn, user_id)
        if account is None:
            raise not_found(f"User {user_id}")
        return account

    def update_profile(self, user_id: int, changes: dict) -> dict:
        """A user changes their own name or email address."""
        with conflict(TAKEN), self.engine.begin() as conn:
            self._check_email(conn, changes.get("email"), user_id)
            if changes:
                users_repo.update_fields(conn, user_id, changes)
            return users_repo.get_by_id(conn, user_id)

    def search(self, **filters) -> tuple[list[dict], int]:
        with self.engine.connect() as conn:
            return users_repo.search(conn, **filters)

    def assignable(self) -> list[dict]:
        with self.engine.connect() as conn:
            return users_repo.assignable(conn)

    def create(self, *, username: str, email: str | None, full_name: str, role: str, password: str) -> dict:
        """An admin creates an account with any role."""
        if username in security.load_users():
            raise AppError(409, f"The username {username} is reserved for a bootstrap account")
        with conflict(TAKEN), self.engine.begin() as conn:
            if users_repo.get_by_username(conn, username) is not None:
                raise AppError(409, f"The username {username} is taken")
            self._check_email(conn, email)
            return users_repo.create(conn, username=username, email=email, full_name=full_name, role=role,
                                     password_hash=security.hash_password(password))

    def admin_update(self, admin: dict, user_id: int, changes: dict) -> dict:
        """An admin changes someone's details, role, status or password.

        A role change, a deactivation or a new password signs the user out everywhere.
        Admins cannot demote or deactivate themselves, so the system always keeps an admin.
        """
        with conflict(TAKEN), self.engine.begin() as conn:
            account = users_repo.get_by_id(conn, user_id)
            if account is None:
                raise not_found(f"User {user_id}")
            if user_id == admin["user_id"] and (
                    changes.get("role", account["role"]) != account["role"] or changes.get("is_active") is False):
                raise AppError(409, "You cannot change your own role or deactivate your own account")
            self._check_email(conn, changes.get("email"), user_id)
            values = {k: v for k, v in changes.items() if k != "password"}
            if "password" in changes:
                values["password_hash"] = security.hash_password(changes["password"])
            if "password" in changes or values.get("role", account["role"]) != account["role"] \
                    or values.get("is_active", account["is_active"]) != account["is_active"]:
                values["tokens_valid_after"] = now_utc()
            if values:
                users_repo.update_fields(conn, user_id, values)
            return users_repo.get_by_id(conn, user_id)

    @staticmethod
    def _check_email(conn, email: str | None, user_id: int | None = None) -> None:
        if email and users_repo.email_in_use(conn, email, user_id):
            raise AppError(409, "That email address is already registered")
