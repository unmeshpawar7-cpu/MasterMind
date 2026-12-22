"""Module 29, Lab B: the new migration is an expand step: it goes up and down, and the old code still works."""
import os
import re
import subprocess
import sys
from pathlib import Path

import sqlalchemy as sa

NEWEST = max(Path("migrations/versions").glob("*.py"), key=lambda p: p.name)
TABLE = (re.search(r'op\.add_column\(\s*"(\w+)"', NEWEST.read_text()) or [None, "?"])[1]


def run(args, url):
    env = {**os.environ, "DATABASE_URL": url, "APP_ENV": "dev"}
    return subprocess.run([sys.executable, "-m", *args], env=env, capture_output=True, text=True)


def columns(url):
    return {c["name"]: c for c in sa.inspect(sa.create_engine(url)).get_columns(TABLE)}


def test_the_newest_migration_adds_priority():
    assert "priority" in NEWEST.read_text() and TABLE != "?"


def test_it_lints_clean():
    r = subprocess.run([sys.executable, "tools/migration_lint.py", str(NEWEST)], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout


def test_up_old_code_down_up(tmp_path):
    url = f"sqlite:///{tmp_path / 'm.db'}"
    r = run(["alembic", "upgrade", "head"], url)
    assert r.returncode == 0, r.stderr[-800:]
    r = run(["app.load"], url)  # the old code: it knows nothing about priority
    assert r.returncode == 0, "the old version's inserts fail after the migration:\n" + r.stderr[-800:]
    cols = columns(url)
    assert "priority" in cols and cols["priority"]["nullable"], "priority must be a nullable column (expand)"
    r = run(["alembic", "downgrade", "-1"], url)
    assert r.returncode == 0, r.stderr[-800:]
    assert "priority" not in columns(url)
    assert run(["alembic", "upgrade", "head"], url).returncode == 0
