# Modules 3-10 | Integrated ticket processing
"""Run from the repository root with uv run python -m app.pipeline."""
import argparse
import csv
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

from alembic import command
from alembic.config import Config

from app import cli, db, ingest, load, load_sources, reconcile, transform
from app.database import get_engine


def export_queries(database: Path, out: Path) -> None:
    with closing(sqlite3.connect(database)) as conn:
        # Module 6 expects a customer name on each ticket. Keep the stored tables normalized.
        conn.execute("""
            CREATE TEMP VIEW tickets AS
            SELECT t.ticket_id, c.name AS customer, t.estimate_hours, t.opened_on, t.status
            FROM main.tickets t JOIN main.customers c USING (customer_id)
        """)
        for query in sorted(Path("sql").glob("q*.sql")):
            columns, rows = db.run(conn, query.read_text(encoding="utf-8"))
            with (out / query.with_suffix(".csv").name).open("w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(columns)
                writer.writerows(rows)


def run(batch: Path, as_of: str | None, worklogs: Path, out: Path, *, demo=False) -> int:
    out.mkdir(parents=True, exist_ok=False)
    print(f"Run folder: {out}")
    if demo:
        from app import sources
        batch = out / sources.FILES_LANDING
        files = sources.ingest_files(landing=batch, manifest_path=out / sources.MANIFEST_FILE)
        print(f"Inbox: {files['rows']} rows, {files['skipped']} duplicate files skipped")
    result = ingest.run(batch, as_of, output=out)
    print(f"{result['accepted']} accepted, {result['quarantined']} quarantined")
    if not result["passed"]:
        print("Quality gate failed", *result["failures"], sep="\n")
        return 1

    source = out / ingest.VALIDATED_FILE.name
    database = out / "tickets.db"
    url = f"sqlite:///{database.resolve().as_posix()}"
    config = Config("alembic.ini")
    config.attributes["database_url"] = url
    command.upgrade(config, "head")
    engine = get_engine(url)
    try:
        customers, tickets = load.load(engine, str(source))
        if tickets != result["accepted"]:
            raise ValueError("Ticket loader rejected validated rows")
        if demo:
            from app.delivery import apply_updates
            source, customers, tickets = apply_updates(out, url, engine)
        logs = load_sources.load(engine, str(worklogs))
        exceptions = reconcile.build_report(engine)
        reconcile.write_report(exceptions, out / "exceptions.csv")
    finally:
        engine.dispose()
    export_queries(database, out)
    cli.main(["app.cli", str(source), str(out / "summary.json")])
    transform.main(source, out)
    print(f"Complete: {customers} customers, {tickets} tickets, {logs} worklogs, "
          f"{len(exceptions)} exceptions. See {out}")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", type=Path, help="Ticket export with exported_at")
    parser.add_argument("--worklogs", type=Path, default=Path(load_sources.DATA_FILE))
    parser.add_argument("--as-of", help="ISO timestamp for the freshness check")
    parser.add_argument("mode", choices=["demo"], nargs="?")
    args = parser.parse_args(argv)
    if args.mode and args.file:
        parser.error("demo uses the bundled inbox, omit --file")
    as_of = args.as_of
    if args.file is None and as_of is None:
        as_of = "2026-12-15T09:00:00"
        print(f"Using sample batch and reference time {as_of}")
    out = Path("reports/runs") / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    return run(args.file or ingest.BATCH_FILE, as_of, args.worklogs, out, demo=args.mode == "demo")


if __name__ == "__main__":
    raise SystemExit(main())
