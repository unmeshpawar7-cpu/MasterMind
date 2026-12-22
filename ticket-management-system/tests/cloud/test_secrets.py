"""Module 27, Lab B: secrets come from files (or the environment), never from the code."""
import pytest

from app import settings
from app.api import security
from app.database import database_url as engine_url

SECRET = "f" * 48


@pytest.fixture(autouse=True)
def clean_env(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    for name in ("APP_ENV", "DATABASE_URL", "DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD",
                 "DB_PASSWORD_FILE", "JWT_SECRET", "JWT_SECRET_FILE"):
        monkeypatch.delenv(name, raising=False)


def test_secret_from_environment(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", SECRET)
    assert settings.read_secret("JWT_SECRET") == SECRET


def test_file_wins_and_newline_is_dropped(monkeypatch, tmp_path):
    (tmp_path / "jwt.txt").write_text(SECRET + "\n")
    monkeypatch.setenv("JWT_SECRET", "from-the-environment")
    monkeypatch.setenv("JWT_SECRET_FILE", str(tmp_path / "jwt.txt"))
    assert settings.read_secret("JWT_SECRET") == SECRET


def test_missing_file_is_a_clear_error(monkeypatch, tmp_path):
    monkeypatch.setenv("JWT_SECRET_FILE", str(tmp_path / "nope.txt"))
    with pytest.raises(settings.SettingsError, match="JWT_SECRET_FILE"):
        settings.read_secret("JWT_SECRET")


def test_default_when_nothing_is_set():
    assert settings.read_secret("JWT_SECRET", "fallback") == "fallback"


def test_database_url_built_from_parts_and_password_file(monkeypatch, tmp_path):
    (tmp_path / "db.txt").write_text("p@ss/word\n")
    monkeypatch.setenv("DB_HOST", "db")
    monkeypatch.setenv("DB_USER", "app_rw")
    monkeypatch.setenv("DB_PASSWORD_FILE", str(tmp_path / "db.txt"))
    assert settings.database_url() == "postgresql://app_rw:p%40ss%2Fword@db:5432/app"


def test_the_app_uses_read_secret_for_its_signing_key(monkeypatch, tmp_path):
    (tmp_path / "jwt.txt").write_text(SECRET + "\n")
    monkeypatch.setenv("JWT_SECRET_FILE", str(tmp_path / "jwt.txt"))
    assert security.secret() == SECRET


def test_the_app_uses_settings_for_its_database(monkeypatch):
    monkeypatch.setenv("DB_HOST", "db")
    monkeypatch.setenv("DB_USER", "app_rw")
    monkeypatch.setenv("DB_PASSWORD", "pw")
    assert engine_url() == "postgresql+psycopg://app_rw:pw@db:5432/app"
