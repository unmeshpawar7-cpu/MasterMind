"""Settings for every environment (Module 27): one place that reads configuration, and refuses unsafe values.

APP_ENV is dev (the default), staging or prod. Values come from the environment, never from the code.
A secret can also come from a file named in NAME_FILE: that is how Docker, Kubernetes and cloud secret
stores hand secrets to a container.

Run:  uv run python -m app.settings      prints the settings with secrets masked; exits 1 if they are unsafe
"""
import logging
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote

from app.config import load_dotenv

ENVS = ("dev", "staging", "prod")
LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")
DEFAULT_DB = "sqlite:///db/dev.db"
# Whole numbers: app.config falls back to the default when one cannot be read.
NUMBERS = ("TOKEN_MINUTES", "MAX_BODY_BYTES", "PIPELINE_STALE_MINUTES", "LOGIN_MAX_FAILURES", "LOGIN_WINDOW_SECONDS")
log = logging.getLogger(__name__)


class SettingsError(ValueError):
    """Configuration that must not be used: the message lists every problem found."""


def read_secret(name: str, default: str | None = None) -> str | None:
    """The value of a secret called name: from the file in NAME_FILE, else from NAME, else default."""
    path = os.environ.get(f"{name}_FILE", "").strip()
    if path:
        file = Path(path)
        if not file.is_file():
            raise SettingsError(f"{name}_FILE: {path} not found")
        return file.read_text(encoding="utf-8").rstrip("\n")
    value = os.environ.get(name)
    return value if value is not None else default


def database_url() -> str:
    """DATABASE_URL if set; else built from DB_HOST, DB_PORT, DB_NAME, DB_USER and the DB_PASSWORD secret; else SQLite."""
    load_dotenv()
    url = os.environ.get("DATABASE_URL", "").strip()
    if url:
        return url
    host = os.environ.get("DB_HOST", "").strip()
    if not host:
        return DEFAULT_DB
    user = os.environ.get("DB_USER", "app")
    password = read_secret("DB_PASSWORD", "") or ""
    port = os.environ.get("DB_PORT", "5432")
    name = os.environ.get("DB_NAME", "app")
    return f"postgresql://{quote(user, safe='')}:{quote(password, safe='')}@{host}:{port}/{name}"


def mask_url(url: str) -> str:
    return re.sub(r"://([^:/@]+):[^@]*@", r"://\1:***@", url)


@dataclass(frozen=True)
class Settings:
    env: str
    database_url: str = field(repr=False)  # it can hold a password
    jwt_secret: str = field(repr=False)
    log_level: str = "INFO"
    debug: bool = False

    def summary(self) -> str:
        jwt = f"set ({len(self.jwt_secret)} characters)" if self.jwt_secret else "not set"
        return (f"APP_ENV={self.env} | database={mask_url(self.database_url)} | JWT_SECRET {jwt} | "
                f"LOG_LEVEL={self.log_level} | DEBUG={self.debug}")


def load() -> Settings:
    """Read the settings for APP_ENV, and refuse unsafe ones (every problem, in one message)."""
    load_dotenv()
    env = os.environ.get("APP_ENV", "dev").strip()
    log_level = os.environ.get("LOG_LEVEL", "INFO").strip().upper()
    debug = os.environ.get("DEBUG", "").strip().lower() in ("1", "true", "yes")
    url = database_url()
    jwt = read_secret("JWT_SECRET", "") or ""
    problems: list[str] = []
    if env not in ENVS:
        problems.append(f"APP_ENV must be one of {', '.join(ENVS)}, not {env!r}")
    if log_level not in LOG_LEVELS:
        problems.append(f"LOG_LEVEL must be one of {', '.join(LOG_LEVELS)}")
    if env in ("staging", "prod"):
        if not url.startswith("postgresql"):
            problems.append(f"{env} needs a PostgreSQL database, not {mask_url(url).split(':')[0]}")
        if len(jwt) < 32 or jwt.startswith("change-me"):
            problems.append(f"{env} needs a real JWT_SECRET of 32 characters or more")
        if debug:
            problems.append(f"DEBUG must be off in {env}")
    for name in NUMBERS:
        value = os.environ.get(name, "").strip()
        if value and not value.isdigit():
            message = f"{name} must be a whole number, not {value!r}"
            if env in ("staging", "prod"):
                problems.append(message)
            else:
                log.warning("%s: using the default", message)
    if problems:
        raise SettingsError("; ".join(problems))
    return Settings(env=env, database_url=url, jwt_secret=jwt, log_level=log_level, debug=debug)


def main() -> int:
    try:
        s = load()
    except SettingsError as err:
        print(f"refusing to start ({os.environ.get('APP_ENV', 'dev')}): {err}")
        return 1
    print(s.summary())
    return 0


if __name__ == "__main__":
    sys.exit(main())
