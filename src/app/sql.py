# Module 8 | Day 4 | Worklog reconciliation
"""Run SQL against the app's database (DATABASE_URL) and print the result as a table.

Usage (from the repository root):
    uv run python -m app.sql "SELECT COUNT(*) FROM <table>"
    uv run python -m app.sql sql/recon/r1_matched.sql
"""
import sys
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from app.database import get_engine
from app.query import show


def run(sql: str, engine: Engine | None = None) -> tuple[list[str], list[tuple]]:
    """Run one statement; return the column names and the rows."""
    engine = engine or get_engine()
    with engine.connect() as conn:
        result = conn.execute(text(sql))
        return list(result.keys()), [tuple(row) for row in result.all()]


def run_file(path: str | Path, engine: Engine | None = None) -> tuple[list[str], list[tuple]]:
    return run(Path(path).read_text(encoding="utf-8"), engine)


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    try:
        columns, rows = run_file(argv[1]) if argv[1].endswith(".sql") else run(argv[1])
    except SQLAlchemyError as err:
        print(f"SQL error: {err.orig if getattr(err, 'orig', None) else err}")
        return 1
    print(show(columns, rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
