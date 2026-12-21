# Module 7 | Day 4 | Query plans
"""Show how the database plans to run a query: its query plan.

Usage:  uv run python -m app.plan ["<SQL>"]
"""
import sys

from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.database import get_engine

DEFAULT_SQL = "SELECT ticket_id, opened_on FROM tickets WHERE status = 'new' ORDER BY opened_on"


def plan(sql: str = DEFAULT_SQL, engine: Engine | None = None) -> list[str]:
    """The plan, one line per step (EXPLAIN QUERY PLAN in SQLite, EXPLAIN in PostgreSQL)."""
    engine = engine or get_engine()
    prefix = "EXPLAIN QUERY PLAN " if engine.dialect.name == "sqlite" else "EXPLAIN "
    with engine.connect() as conn:
        return [str(row[-1]) for row in conn.execute(text(prefix + sql)).all()]


if __name__ == "__main__":
    sql = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_SQL
    print(sql)
    for line in plan(sql):
        print("  " + line)
