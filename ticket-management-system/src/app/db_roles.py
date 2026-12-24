"""Give the API its own database login, with only the rights it needs (Module 27).

Run by the migrate job, connected as the owner, after the migrations and the data load:
    python -m app.db_roles
The login's name is APP_DB_USER (default app_rw); its password is the APP_DB_PASSWORD secret
(or a file named in APP_DB_PASSWORD_FILE). The owner keeps the right to change tables; the API does not.
"""
import os
import re
import sys

from sqlalchemy import text

from app.database import get_engine
from app.settings import SettingsError, read_secret


# What the API may do: everything it needs, and no more (no CREATE, ALTER or DROP). It may delete only unused
# categories and a pipeline run's rejected rows; tickets, comments, accounts and the history can't be deleted.
GRANTS: list[str] = [
    "GRANT CONNECT ON DATABASE {db} TO {user}",
    "GRANT USAGE ON SCHEMA public TO {user}",
    "GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA public TO {user}",
    "GRANT DELETE ON categories, pipeline_rejections TO {user}",
    "GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {user}",
]


def main() -> int:
    user = os.environ.get("APP_DB_USER", "app_rw")
    if not re.fullmatch(r"[a-z_][a-z0-9_]{0,30}", user):
        print(f"APP_DB_USER {user!r} is not a plain lower-case name")
        return 1
    try:
        password = read_secret("APP_DB_PASSWORD")
    except SettingsError as err:
        print(err)
        return 1
    if not password:
        print("APP_DB_PASSWORD (or APP_DB_PASSWORD_FILE) is not set")
        return 1
    if not GRANTS:
        print("GRANTS is empty: the API's login would not be able to read anything")
        return 1
    engine = get_engine()
    if engine.dialect.name != "postgresql":
        print("app.db_roles needs PostgreSQL")
        return 1
    literal = "'" + password.replace("'", "''") + "'"
    with engine.begin() as conn:
        db = conn.execute(text("SELECT current_database()")).scalar()
        exists = conn.execute(text("SELECT 1 FROM pg_roles WHERE rolname = :u"), {"u": user}).scalar()
        conn.execute(text(f'{"ALTER" if exists else "CREATE"} ROLE "{user}" LOGIN PASSWORD {literal}'))
        for grant in GRANTS:
            conn.execute(text(grant.format(db=f'"{db}"', user=f'"{user}"')))
    print(f"database login {user}: {len(GRANTS)} grants")
    return 0


if __name__ == "__main__":
    sys.exit(main())
