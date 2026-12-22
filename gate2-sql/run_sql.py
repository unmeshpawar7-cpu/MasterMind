# Module 13 | Gate 2 | Integrated delivery
"""Run one SQL file against the Gate 2 dataset and print the result as a table.

Usage, in this folder:  uv run python run_sql.py answers/q1.sql
Standard library only; the data is rebuilt from gate2.sql every time, so nothing you run can damage it.
"""
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main():
    if len(sys.argv) != 2:
        print("usage: uv run python run_sql.py answers/q1.sql")
        return 2
    sql = Path(sys.argv[1]).read_text(encoding="utf-8")
    body = "\n".join(l for l in sql.splitlines() if not l.strip().startswith("--")).strip().rstrip(";")
    if not body:
        print("The file has no query yet.")
        return 1
    con = sqlite3.connect(":memory:")
    con.executescript((HERE / "gate2.sql").read_text(encoding="utf-8"))
    try:
        cur = con.execute(body)
    except sqlite3.Error as error:
        print(f"SQL error: {error}")
        return 1
    names = [d[0] for d in cur.description]
    rows = cur.fetchall()
    widths = [max(len(str(x)) for x in [n] + [r[i] for r in rows]) for i, n in enumerate(names)]
    print("  ".join(n.ljust(w) for n, w in zip(names, widths)))
    for r in rows:
        print("  ".join(str(v).ljust(w) for v, w in zip(r, widths)))
    print(f"({len(rows)} rows)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
