# Module 6 | SQLite and SQL queries
"""Self-checker for the Module 6 lab: six SQL queries.

Run from the repository root:  uv run python check_sql.py
"""
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path.cwd()
EXPECTED = json.loads(r"""{"count": 30, "queries": {"q1_attention": [["T-104", "Bluebell Bank", 17.3], ["T-115", "Northwind", 35.5], ["T-105", "Pine Hotels", 21.6], ["T-129", "Pine Hotels", 8.2], ["T-117", "Metro Clinic", 28.1], ["T-109", "Pine Hotels", 9.7], ["T-116", "Bluebell Bank", 30.7], ["T-108", "Bluebell Bank", 37.4], ["T-119", "Sunrise School", 22.6], ["T-102", "Sunrise School", 6.2], ["T-130", "Delta Freight", 20.4], ["T-111", "Northwind", 24.4], ["T-123", "Delta Freight", 9.0]], "q2_top_december": [["T-118", "2026-12-25", 39.9], ["T-108", "2026-12-26", 37.4], ["T-107", "2026-12-26", 31.6], ["T-116", "2026-12-14", 30.7], ["T-122", "2026-12-30", 28.4]], "q3_by_status": [["in_progress", 13, 332.8], ["new", 13, 271.1], ["resolved", 4, 75.7]], "q4_busy_parties": [["Northwind", 7, 191.9], ["Bluebell Bank", 6, 164.4], ["Metro Clinic", 5, 125.4], ["Sunrise School", 5, 87.5], ["Delta Freight", 4, 70.9]], "q5_above_average": [["Northwind", 191.9], ["Bluebell Bank", 164.4], ["Metro Clinic", 125.4]], "q6_rank_in_status": [["in_progress", "T-118", 39.9, 1], ["in_progress", "T-128", 39.6, 2], ["in_progress", "T-120", 35.9, 3], ["in_progress", "T-121", 32.0, 4], ["in_progress", "T-113", 29.3, 5], ["in_progress", "T-122", 28.4, 6], ["in_progress", "T-124", 27.7, 7], ["in_progress", "T-110", 26.2, 8], ["in_progress", "T-103", 25.8, 9], ["in_progress", "T-127", 23.9, 10], ["in_progress", "T-101", 20.5, 11], ["in_progress", "T-112", 2.7, 12], ["in_progress", "T-126", 0.9, 13], ["new", "T-108", 37.4, 1], ["new", "T-115", 35.5, 2], ["new", "T-116", 30.7, 3], ["new", "T-117", 28.1, 4], ["new", "T-111", 24.4, 5], ["new", "T-119", 22.6, 6], ["new", "T-105", 21.6, 7], ["new", "T-130", 20.4, 8], ["new", "T-104", 17.3, 9], ["new", "T-109", 9.7, 10], ["new", "T-123", 9.0, 11], ["new", "T-129", 8.2, 12], ["new", "T-102", 6.2, 13], ["resolved", "T-107", 31.6, 1], ["resolved", "T-125", 26.7, 2], ["resolved", "T-114", 13.8, 3], ["resolved", "T-106", 3.6, 4]]}}""")
passed = 0
total = 7


def ok(msg):
    global passed
    passed += 1
    print(f"[PASS] {msg}")


def todo(msg):
    print(f"[TODO] {msg}")


def norm(rows):
    out = []
    for row in rows:
        out.append([round(v, 2) if isinstance(v, float) else v for v in row])
    return out


if not (ROOT / "src" / "app").is_dir():
    print("Run this from the repository root (the folder with src/ and sql/).")
    sys.exit(1)

print("Checking your SQL queries\n")
try:
    from app import db
    conn = db.build()
    count = conn.execute(f"SELECT COUNT(*) FROM {db.TABLE}").fetchone()[0]
except Exception as err:
    print(f"[TODO] Step 1: the database does not build: {err}")
    print(f"\n0 of {total} checks passed.")
    sys.exit(1)

if count == EXPECTED["count"]:
    ok(f"db/app.db builds with {count} rows in {db.TABLE}")
else:
    todo(f"Step 1: expected {EXPECTED['count']} rows in {db.TABLE}, found {count}. Copy data/{db.TABLE}_db.csv in")

for n, (name, want) in enumerate(EXPECTED["queries"].items(), start=1):
    path = ROOT / "sql" / f"{name}.sql"
    label = f"TODO {n} ({path.relative_to(ROOT)})"
    if not path.exists():
        todo(f"{label}: file missing")
        continue
    sql = path.read_text(encoding="utf-8")
    try:
        columns, rows = db.run(conn, sql)
    except sqlite3.Error as err:
        todo(f"{label}: SQL error: {err}")
        continue
    got = norm(rows)
    if got == want:
        ok(f"{name}: {len(got)} row{'s' if len(got) != 1 else ''}, all correct")
    elif rows and rows[0] == ("TODO",):
        todo(f"{label}: write the query")
    elif len(got) != len(want):
        todo(f"{label}: {len(got)} rows, expected {len(want)}")
    elif got and len(got[0]) != len(want[0]):
        todo(f"{label}: {len(got[0])} columns, expected {len(want[0])}")
    elif sorted(map(str, got)) == sorted(map(str, want)):
        todo(f"{label}: the right rows, in the wrong order (check ORDER BY)")
    else:
        first = next(i for i, (g, w) in enumerate(zip(got, want)) if g != w)
        todo(f"{label}: row {first + 1} is {tuple(got[first])}, expected {tuple(want[first])}")

print(f"\n{passed} of {total} checks passed.")
if passed == total:
    print("\nDone. Commit sql/, src/app/db.py, src/app/query.py and the data file, then open the pull request.")
