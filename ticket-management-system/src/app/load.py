"""Load the data file into the database: customers first, then tickets.

Usage (from the repository root, after: uv run alembic upgrade head):
    uv run python -m app.load            # refuses when the database holds work this reset would destroy
    uv run python -m app.load --if-empty # for start-up: fill a new database, leave a used one alone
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


def app_data(conn: Connection, known: set[str] | None = None) -> dict[str, int]:
    """Tickets that are not in the data file (known: its IDs) and comments: what a reset would delete."""
    if known is None:
        known = {r.ticket_id for r in load_records(DATA_FILE)[0]}
    raised = conn.execute(select(func.count()).select_from(tickets)
                          .where(tickets.c.ticket_id.not_in(known))).scalar_one()
    comments = conn.execute(select(func.count()).select_from(ticket_comments)).scalar_one()
    return {"tickets raised in the app": raised, "comments": comments}


def recorded_changes(conn: Connection) -> int:
    """History entries made by people or the pipeline (the seed's own do not count)."""
    return conn.execute(select(func.count()).select_from(ticket_activity)
                        .where(ticket_activity.c.action != "seeded")).scalar_one()


def in_use(conn: Connection) -> bool:
    """True once the database has held tickets, even when all of them were deleted since."""
    return any(conn.execute(select(table).limit(1)).first() is not None for table in (tickets, ticket_activity))


def load(engine: Engine | None = None, data_file: str = DATA_FILE, force: bool = False) -> tuple[int, int]:
    """Replace the rows in both tables with the good records from the data file.

    A reset also clears comments and history, so old history never attaches to the reloaded tickets.
    Without force it refuses when the database holds other tickets, comments or changes made since.
    """
    engine = engine or get_engine()
    records, _errors = load_records(data_file)
    names = sorted({r.customer for r in records})
    with engine.begin() as conn:  # one transaction: all or nothing
        held = {**app_data(conn, {r.ticket_id for r in records}), "recorded changes": recorded_changes(conn)}
        found = {k: v for k, v in held.items() if v}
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
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--force", action="store_true", help="reset even when app data would be lost")
    choice.add_argument("--if-empty", action="store_true", help="load only into a new database; never reset")
    args = parser.parse_args(argv)
    engine = get_engine()
    if args.if_empty:
        with engine.connect() as conn:
            if in_use(conn):
                print("kept: this database is already in use")
                return 0
    try:
        parties, rows = load(engine, force=args.force)
    except AppDataPresent as err:
        print(f"not loaded: {err}")
        return 1
    print(f"loaded {parties} customers and {rows} tickets")
    return 0


if __name__ == "__main__":
    sys.exit(main())
