# Module 6 | SQLite and SQL queries
"""Put the app's records into a SQLite database, and run SQL against it.

SQLite is a database in a single file, built into Python: nothing to install.
The SQL we write runs on PostgreSQL too; Module 7 moves the app there.
"""
import sqlite3
from dataclasses import astuple
from datetime import date
from pathlib import Path

from app.loaders import load_records

TABLE = "tickets"
DATA_FILE = Path("data/tickets_db.csv")
DB_FILE = Path("db/app.db")

SCHEMA = """
CREATE TABLE tickets (
    ticket_id TEXT PRIMARY KEY,
    customer TEXT NOT NULL,
    estimate_hours REAL NOT NULL,
    opened_on TEXT NOT NULL,
    status TEXT NOT NULL
)
"""


def build(data_file: Path | str = DATA_FILE, db_file: Path | str = DB_FILE) -> sqlite3.Connection:
    """Create the database from scratch: one table, filled with the good records from the data file."""
    db_file = Path(db_file)
    db_file.parent.mkdir(parents=True, exist_ok=True)
    db_file.unlink(missing_ok=True)
    conn = sqlite3.connect(db_file)
    conn.execute(SCHEMA)
    records, _errors = load_records(data_file)
    rows = [tuple(v.isoformat() if isinstance(v, date) else v for v in astuple(r)) for r in records]
    conn.executemany(f"INSERT INTO {TABLE} VALUES (?, ?, ?, ?, ?)", rows)
    conn.commit()
    return conn


def run(conn: sqlite3.Connection, sql: str) -> tuple[list[str], list[tuple]]:
    """Run one SQL statement. Return the column names and the rows."""
    cursor = conn.execute(sql)
    columns = [c[0] for c in cursor.description] if cursor.description else []
    return columns, cursor.fetchall()
