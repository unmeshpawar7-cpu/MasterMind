"""Module 27, Lab A: the same code, three environments, and unsafe settings refused."""
import pytest

from app import settings

GOOD_SECRET = "s" * 40
PG = "postgresql://app_rw:pw@db:5432/app"


@pytest.fixture(autouse=True)
def clean_env(monkeypatch, tmp_path):
    """Run each test in an empty folder (no .env) with none of the app's variables set."""
    monkeypatch.chdir(tmp_path)
    for name in ("APP_ENV", "DATABASE_URL", "DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD",
                 "DB_PASSWORD_FILE", "JWT_SECRET", "JWT_SECRET_FILE", "LOG_LEVEL", "DEBUG"):
        monkeypatch.delenv(name, raising=False)


def test_dev_defaults_work_with_nothing_set():
    s = settings.load()
    assert s.env == "dev"
    assert s.database_url.startswith("sqlite")


def test_unknown_environment_is_refused(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    with pytest.raises(settings.SettingsError, match="APP_ENV"):
        settings.load()


def test_bad_log_level_is_refused(monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "LOUD")
    with pytest.raises(settings.SettingsError, match="LOG_LEVEL"):
        settings.load()


@pytest.mark.parametrize("env", ["staging", "prod"])
def test_staging_and_prod_refuse_sqlite(monkeypatch, env):
    monkeypatch.setenv("APP_ENV", env)
    monkeypatch.setenv("JWT_SECRET", GOOD_SECRET)
    with pytest.raises(settings.SettingsError, match="PostgreSQL"):
        settings.load()


@pytest.mark.parametrize("secret", ["short", "change-me-to-a-long-random-value-of-32-characters-or-more"])
def test_staging_refuses_weak_or_placeholder_secret(monkeypatch, secret):
    monkeypatch.setenv("APP_ENV", "staging")
    monkeypatch.setenv("DATABASE_URL", PG)
    monkeypatch.setenv("JWT_SECRET", secret)
    with pytest.raises(settings.SettingsError, match="JWT_SECRET"):
        settings.load()


def test_prod_refuses_debug(monkeypatch):
    monkeypatch.setenv("APP_ENV", "prod")
    monkeypatch.setenv("DATABASE_URL", PG)
    monkeypatch.setenv("JWT_SECRET", GOOD_SECRET)
    monkeypatch.setenv("DEBUG", "true")
    with pytest.raises(settings.SettingsError, match="DEBUG"):
        settings.load()


def test_all_problems_reported_at_once(monkeypatch):
    monkeypatch.setenv("APP_ENV", "prod")
    monkeypatch.setenv("DEBUG", "1")
    with pytest.raises(settings.SettingsError) as err:
        settings.load()
    message = str(err.value)
    assert "PostgreSQL" in message and "JWT_SECRET" in message and "DEBUG" in message


def test_good_staging_settings_load(monkeypatch):
    monkeypatch.setenv("APP_ENV", "staging")
    monkeypatch.setenv("DATABASE_URL", PG)
    monkeypatch.setenv("JWT_SECRET", GOOD_SECRET)
    s = settings.load()
    assert (s.env, s.debug) == ("staging", False)


def test_summary_never_shows_secrets(monkeypatch):
    monkeypatch.setenv("APP_ENV", "staging")
    monkeypatch.setenv("DATABASE_URL", "postgresql://app_rw:Very-Secret-Pw@db:5432/app")
    monkeypatch.setenv("JWT_SECRET", GOOD_SECRET)
    s = settings.load()
    text = s.summary() + repr(s)
    assert "Very-Secret-Pw" not in text and GOOD_SECRET not in text
