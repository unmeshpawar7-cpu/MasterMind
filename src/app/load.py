# Module 7 | Day 3 | Database setup and loading
"""Load the data file into the database: customers first, then tickets.

Usage (from the repository root, after: uv run alembic upgrade head):
    uv run python -m app.load
"""
from sqlalchemy import delete, insert, select
from sqlalchemy.engine import Engine

from app.database import get_engine
from app.loaders import load_records
from app.schema import customers, tickets

DATA_FILE = "data/tickets_db.csv"


def load(engine: Engine | None = None, data_file: str = DATA_FILE) -> tuple[int, int]:
    """Replace the rows in both tables with the good records from the data file."""
    engine = engine or get_engine()
    records, _errors = load_records(data_file)
    names = sorted({r.customer for r in records})
    with engine.begin() as conn:  # one transaction: all or nothing
        conn.execute(delete(tickets))
        conn.execute(delete(customers))
        conn.execute(insert(customers), [{"name": n} for n in names])
        ids = dict(conn.execute(select(customers.c.name, customers.c.customer_id)).all())
        rows = [
            {"ticket_id": r.ticket_id, "customer_id": ids[r.customer], "estimate_hours": r.estimate_hours,
             "opened_on": r.opened_on, "status": r.status}
            for r in records
        ]
        conn.execute(insert(tickets), rows)
    return len(names), len(rows)


if __name__ == "__main__":
    parties, rows = load()
    print(f"loaded {parties} customers and {rows} tickets")
