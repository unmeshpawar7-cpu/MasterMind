"""Load the data file into the database: customers first, then tickets.

Usage (from the repository root, after: uv run alembic upgrade head):
    uv run python -m app.load            # refuses when the app already holds its own tickets or comments
    uv run python -m app.load --force    # reset anyway: every ticket, comment and history entry goes
"""
import argparse
import sys

from sqlalchemy import delete, func, insert, select
from sqlalchemy.engine import Connection, Engine

from app.database import get_engine
from app.loaders import load_records
from app.schema import customers, ticket_activity, ticket_comments, tickets

DATA_FILE = "data/tickets_db.csv"


class AppDataPresent(RuntimeError):
    """The database holds work done in the app, which a reset would destroy."""


def app_data(conn: Connection) -> dict[str, int]:
    """Tickets raised in the app (IDs T-1000 and up) and comments: what a reset would delete."""
    raised = conn.execute(select(func.count()).select_from(tickets)
                          .where(func.length(tickets.c.ticket_id) > len("T-000"))).scalar_one()
    comments = conn.execute(select(func.count()).select_from(ticket_comments)).scalar_one()
    return {"tickets raised in the app": raised, "comments": comments}


def load(engine: Engine | None = None, data_file: str = DATA_FILE, force: bool = False) -> tuple[int, int]:
    """Replace the rows in both tables with the good records from the data file.

    A reset also clears comments and history, so old history never attaches to the reloaded tickets.
    Without force it refuses when the app already holds its own tickets or comments.
    """
    engine = engine or get_engine()
    records, _errors = load_records(data_file)
    names = sorted({r.customer for r in records})
    with engine.begin() as conn:  # one transaction: all or nothing
        found = {k: v for k, v in app_data(conn).items() if v}
        if found and not force:
            raise AppDataPresent("the database holds " + ", ".join(f"{v} {k}" for k, v in found.items())
                                 + "; rerun with --force to delete them")
        conn.execute(delete(ticket_activity))
        conn.execute(delete(ticket_comments))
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--force", action="store_true", help="reset even when app data would be lost")
    args = parser.parse_args(argv)
    try:
        parties, rows = load(force=args.force)
    except AppDataPresent as err:
        print(f"not loaded: {err}")
        return 1
    print(f"loaded {parties} customers and {rows} tickets")
    return 0


if __name__ == "__main__":
    sys.exit(main())
