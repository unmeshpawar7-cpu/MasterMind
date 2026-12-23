# Module 8 | Day 4 | Worklog reconciliation
"""Self-checker for the Module 8 lab: joins, reconciliation and the exception report.

Run from the repository root:  uv run python check_recon.py
It never touches your own database: it migrates and loads a temporary SQLite file.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path.cwd()
EXPECTED = json.loads(r"""{"sources": 32, "queries": {"r1_matched": [["T-101", "W-029", 20.5, 20.5], ["T-102", "W-001", 6.2, 6.2], ["T-103", "W-006", 25.8, 25.8], ["T-104", "W-014", 17.3, 17.3], ["T-105", "W-003", 21.6, 21.6], ["T-107", "W-010", 31.6, 31.6], ["T-108", "W-008", 37.4, 37.4], ["T-109", "W-009", 9.7, 9.7], ["T-109", "W-027", 9.7, 9.7], ["T-110", "W-031", 26.2, 26.2], ["T-111", "W-023", 24.4, 24.4], ["T-112", "W-018", 2.7, 2.7], ["T-113", "W-025", 29.3, 32.3], ["T-115", "W-007", 35.5, 35.5], ["T-116", "W-022", 30.7, 30.7], ["T-118", "W-011", 39.9, 39.9], ["T-119", "W-005", 22.6, 22.6], ["T-120", "W-013", 35.9, 35.9], ["T-122", "W-032", 28.4, 28.9], ["T-123", "W-026", 9.0, 9.5], ["T-124", "W-017", 27.7, 30.7], ["T-125", "W-030", 26.7, 26.7], ["T-126", "W-015", 0.9, 0.9], ["T-128", "W-004", 39.6, 39.6], ["T-128", "W-019", 39.6, 39.6], ["T-129", "W-012", 8.2, 8.2], ["T-130", "W-021", 20.4, 20.4]], "r2_unmatched_records": [["T-106", 3.6], ["T-114", 13.8], ["T-117", 28.1], ["T-121", 32.0], ["T-127", 23.9]], "r3_orphan_sources": [["W-002", "t 127", 23.9], ["W-016", " t-106 ", 3.6], ["W-020", "T-204", 2.0], ["W-024", "T-199", 2.0], ["W-028", "T117", 28.1]], "r4_value_mismatch": [["T-113", "W-025", 29.3, 32.3, 3.0], ["T-124", "W-017", 27.7, 30.7, 3.0]], "r5_duplicates": [["T-109", "W-009", "W-027"], ["T-128", "W-004", "W-019"]], "r6_normalised_match": [["W-002", "t 127", "T-127"], ["W-016", " t-106 ", "T-106"], ["W-028", "T117", "T-117"]]}, "report": {"missing_worklog": 2, "unknown_reference": 2, "reference_format": 3, "value_mismatch": 2, "duplicate": 2, "name_mismatch": 2}}""")
SRC = "worklogs"
passed = 0
total = 7


def ok(msg):
    global passed
    passed += 1
    print(f"[PASS] {msg}")


def todo(msg):
    print(f"[TODO] {msg}")


def norm(rows):
    return [[round(v, 2) if isinstance(v, float) else v for v in row] for row in rows]


print("Checking your reconciliation\n")

# 1 - kit in place
need = [ROOT / "data" / f"{SRC}.csv", ROOT / "src" / "app" / "load_sources.py", ROOT / "src" / "app" / "reconcile.py",
        ROOT / "src" / "app" / "sql.py", ROOT / "sql" / "recon"]
if all(p.exists() for p in need):
    ok(f"The kit files are in place (data/{SRC}.csv, sql/recon/, reconcile.py)")
else:
    todo("Step 1: copy the kit files in: " + ", ".join(str(p.relative_to(ROOT)) for p in need if not p.exists()))
    print(f"\n{passed} of {total} checks passed.")
    sys.exit(1)

# 2 - migration for the new table; both loads work
tmp = Path(tempfile.mkdtemp())
url = f"sqlite:///{tmp / 'check.db'}"
os.environ["DATABASE_URL"] = url
proc = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=ROOT, capture_output=True, text=True,
                      env=dict(os.environ))
engine = None
try:
    from sqlalchemy import inspect
    from app.database import get_engine
    from app.load import load
    from app.load_sources import load as load_sources
    from app.sql import run_file
    engine = get_engine(url)
    tables = set(inspect(engine).get_table_names())
    if proc.returncode == 0 and SRC in tables:
        load(engine)
        n = load_sources(engine)
        if n == EXPECTED["sources"]:
            ok(f"A migration creates {SRC}; the records and {n} {SRC} load")
        else:
            todo(f"TODO 1: loaded {n} {SRC}, expected {EXPECTED['sources']}")
    else:
        todo(f"TODO 1: autogenerate and run a migration for {SRC} (alembic upgrade head)")
        engine = None
except Exception as err:  # noqa: BLE001
    todo(f"TODO 1: {err}")
    engine = None


def query_ok(name):
    """(True, '') when sql/recon/<name>.sql returns exactly the expected rows."""
    path = ROOT / "sql" / "recon" / f"{name}.sql"
    want = EXPECTED["queries"][name]
    try:
        _, rows = run_file(path, engine)
    except Exception as err:  # noqa: BLE001
        msg = str(getattr(err, "orig", err)).splitlines()[0]
        return False, f"{name}.sql: SQL error: {msg}"
    got = norm(rows)
    if got == want:
        return True, ""
    if rows and rows[0] == ("TODO",):
        return False, f"{name}.sql: write the query"
    if len(got) != len(want):
        return False, f"{name}.sql: {len(got)} rows, expected {len(want)}"
    if got and len(got[0]) != len(want[0]):
        return False, f"{name}.sql: {len(got[0])} columns, expected {len(want[0])}"
    if sorted(map(str, got)) == sorted(map(str, want)):
        return False, f"{name}.sql: the right rows, in the wrong order (check ORDER BY)"
    i = next(k for k, (g, w) in enumerate(zip(got, want)) if g != w)
    return False, f"{name}.sql: row {i + 1} is {tuple(got[i])}, expected {tuple(want[i])}"


STEPS = [
    ("TODO 2", ["r1_matched", "r2_unmatched_records"], "INNER JOIN and LEFT JOIN anti join"),
    ("TODO 3", ["r3_orphan_sources", "r6_normalised_match"], "orphans and messy references"),
    ("TODO 4", ["r4_value_mismatch"], "differences beyond the tolerance"),
    ("TODO 5", ["r5_duplicates"], "duplicates with a self join"),
]
for label, names, what in STEPS:
    if engine is None:
        todo(f"{label}: {what} (needs TODO 1 first)")
        continue
    results = [query_ok(n) for n in names]
    if all(r[0] for r in results):
        ok(f"{label}: {what}: " + ", ".join(f"{n} ({len(EXPECTED['queries'][n])} rows)" for n in names))
    else:
        todo(f"{label}: " + "; ".join(r[1] for r in results if not r[0]))

# 7 - the exception report
if engine is None:
    todo("TODO 6: the exception report (needs TODO 1 first)")
else:
    try:
        from app.reconcile import build_report, name_similarity
        same = name_similarity("ACME SUPPLIES PVT LTD", "Acme Supplies")
        report = build_report(engine)
        counts = {}
        for row in report:
            counts[row["category"]] = counts.get(row["category"], 0) + 1
        if same == 1.0 and counts == EXPECTED["report"]:
            ok("TODO 6: the exception report: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
        else:
            todo(f"TODO 6: report counts {dict(sorted(counts.items()))}, expected {dict(sorted(EXPECTED['report'].items()))}")
    except NotImplementedError as err:
        todo(f"{err}: finish name_similarity in src/app/reconcile.py")
    except Exception as err:  # noqa: BLE001
        todo(f"TODO 6: {err}")

print(f"\n{passed} of {total} checks passed.")
if passed == total:
    print("\nDone. Run uv run python -m app.reconcile, commit, and open the pull request.")
