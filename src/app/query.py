# Module 6 | SQLite and SQL queries
"""Run SQL against the app's database and print the result as a table.

Usage (from the repository root):
    uv run python -m app.query sql/q1_attention.sql
    uv run python -m app.query "SELECT COUNT(*) FROM <table>"
The database is rebuilt from the data file every time, so it is always fresh.
"""
import sqlite3
import sys
from pathlib import Path

from app import db


def show(columns: list[str], rows: list[tuple]) -> str:
    """Format rows as a plain-text table."""
    cells = [[str(c) for c in columns]] + [["NULL" if v is None else str(v) for v in row] for row in rows]
    widths = [max(len(r[i]) for r in cells) for i in range(len(columns))]
    lines = ["  ".join(v.ljust(w) for v, w in zip(r, widths)).rstrip() for r in cells]
    lines.insert(1, "  ".join("-" * w for w in widths))
    lines.append(f"({len(rows)} row{'s' if len(rows) != 1 else ''})")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    arg = argv[1]
    sql = Path(arg).read_text(encoding="utf-8") if arg.endswith(".sql") else arg
    conn = db.build()
    try:
        columns, rows = db.run(conn, sql)
    except sqlite3.Error as err:
        print(f"SQL error: {err}")
        return 1
    print(show(columns, rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
