# Module 8 | Day 4 | Worklog reconciliation
"""Load the second source, data/worklogs.csv, into the worklogs table as it arrived.

Usage (after: uv run alembic upgrade head and uv run python -m app.load):
    uv run python -m app.load_sources
"""
import csv
from datetime import date

from sqlalchemy import delete, insert
from sqlalchemy.engine import Engine

from app.database import get_engine
from app.schema import worklogs

DATA_FILE = "data/worklogs.csv"


def load(engine: Engine | None = None, data_file: str = DATA_FILE) -> int:
    """Replace the rows in worklogs with the file's rows. References are kept exactly as written."""
    engine = engine or get_engine()
    with open(data_file, newline="", encoding="utf-8") as f:
        rows = [
            {**row, "hours_logged": float(row["hours_logged"]), "logged_on": date.fromisoformat(row["logged_on"])}
            for row in csv.DictReader(f)
        ]
    with engine.begin() as conn:
        conn.execute(delete(worklogs))
        conn.execute(insert(worklogs), rows)
    return len(rows)


if __name__ == "__main__":
    print(f"loaded {load()} worklogs")
