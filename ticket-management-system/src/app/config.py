"""Load the app's settings from environment variables and a local .env file."""
import os
from pathlib import Path


def load_dotenv(path: Path = Path(".env")) -> None:
    """Read KEY=VALUE lines from .env into the environment (existing values win)."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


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


PRODUCTION = ("prod", "production")


def get_settings() -> dict:
    load_dotenv()
    production = os.environ.get("APP_ENV", "dev").strip().lower() in PRODUCTION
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
