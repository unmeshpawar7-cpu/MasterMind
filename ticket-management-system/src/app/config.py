"""Load the app's settings from environment variables and a local .env file."""
import os
from pathlib import Path


_files: dict[str, tuple[tuple[int, int], dict[str, str]]] = {}   # path: (time and size when read, its values)


def _read_dotenv(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values.setdefault(key.strip(), value.strip())
    return values


def load_dotenv(path: Path = Path(".env")) -> None:
    """Read KEY=VALUE lines from .env into the environment (existing values win).

    This runs on every signed-in request, so the file is read again only after it has changed.
    """
    try:
        stat = path.stat()
    except OSError:
        return
    name, stamp = os.path.abspath(path), (stat.st_mtime_ns, stat.st_size)
    if name not in _files or _files[name][0] != stamp:
        _files[name] = (stamp, _read_dotenv(path))
    for key, value in _files[name][1].items():
        os.environ.setdefault(key, value)


def env_int(name: str, default: int) -> int:
    """An integer setting; a missing or malformed value falls back to the default."""
    value = os.environ.get(name, "").strip()
    return int(value) if value.isdigit() else default


def env_bool(name: str, default: bool) -> bool:
    value = os.environ.get(name, "").strip().lower()
    if value in {"1", "true", "yes", "on"}:
        return True
    if value in {"0", "false", "no", "off"}:
        return False
    return default


# Every other name counts as production, so a misspelt APP_ENV can never switch the protections off.
NOT_PRODUCTION = ("", "dev", "development", "local", "test", "testing", "ci", "staging")


def get_settings() -> dict:
    load_dotenv()
    production = os.environ.get("APP_ENV", "dev").strip().lower() not in NOT_PRODUCTION
    return {
        "app_name": os.environ.get("APP_NAME", "ticket-management-system"),
        "environment": os.environ.get("APP_ENV", "dev"),
        "database_url": os.environ.get("DATABASE_URL", ""),
        "log_level": os.environ.get("LOG_LEVEL", "INFO").upper(),
        "token_minutes": env_int("TOKEN_MINUTES", 30),
        # In production, self-registration and the interactive API docs are off unless switched on.
        "allow_registration": env_bool("ALLOW_REGISTRATION", not production),
        "api_docs": env_bool("API_DOCS", not production),
        # The landing page's live ticket totals (no sign-in). Off in production unless switched on.
        "public_stats": env_bool("PUBLIC_STATS", not production),
        "production": production,
        "max_body_bytes": env_int("MAX_BODY_BYTES", 1_048_576),
        "pipeline_stale_minutes": env_int("PIPELINE_STALE_MINUTES", 60),
        "login_max_failures": env_int("LOGIN_MAX_FAILURES", 5),
        "login_window_seconds": env_int("LOGIN_WINDOW_SECONDS", 900),
        # Module 16: browser apps on other origins that may call the API (React on :5173, Angular on :4200).
        "cors_origins": [o.strip() for o in os.environ.get("CORS_ORIGINS", "http://localhost:5173,http://localhost:4200").split(",") if o.strip()],
    }


def mask(secret: str) -> str:
    """Show only the first 4 characters of a secret."""
    return secret[:4] + "..." if secret else "(not set)"


if __name__ == "__main__":
    s = get_settings()
    print(f"App: {s['app_name']} | Env: {s['environment']} | DB: {mask(s['database_url'])}")
