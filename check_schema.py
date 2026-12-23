# Module 7 | Day 3 | Database setup and loading
"""Self-checker for the Module 7 Day 3 lab: keys and rules in src/app/schema.py.

Run from the repository root:  uv run python check_schema.py
"""
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path.cwd()
passed = 0
total = 7


def ok(msg):
    global passed
    passed += 1
    print(f"[PASS] {msg}")


def todo(msg):
    print(f"[TODO] {msg}")


if not (ROOT / "src" / "app").is_dir():
    print("Run this from the repository root (the folder with src/).")
    sys.exit(1)

print("Checking your schema\n")
try:
    from sqlalchemy import insert, inspect, select, func
    from sqlalchemy.exc import IntegrityError
    from app.database import get_engine
    from app import schema
    parties, records = schema.customers, schema.tickets
except Exception as err:  # noqa: BLE001
    print(f"[TODO] Step 1: the schema does not import: {err}")
    print("       Did you run: uv add sqlalchemy ?")
    print(f"\n0 of {total} checks passed.")
    sys.exit(1)

GOOD = {"ticket_id": "T-900", "customer_id": 1, "estimate_hours": 2.5,
        "opened_on": date.fromisoformat("2026-12-10"), "status": "new"}


def fresh():
    """A new empty database file with the schema and one customer."""
    path = Path(tempfile.mkdtemp()) / "check.db"
    engine = get_engine(f"sqlite:///{path}")
    schema.metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(insert(parties), [{"customer_id": 1, "name": "First"}])
    return engine


def rejected(row_changes, twice=False):
    """True if the database refuses the good row with these changes."""
    engine = fresh()
    row = {**GOOD, **row_changes}
    try:
        with engine.begin() as conn:
            conn.execute(insert(records), [row])
            if twice:
                conn.execute(insert(records), [row])
    except IntegrityError:
        return True
    return False


results = []

# 1 - the schema builds and the customers table works (given as the example)
try:
    engine = fresh()
    names = set(inspect(engine).get_table_names())
    dup = False
    try:
        with engine.begin() as conn:
            conn.execute(insert(parties), [{"name": "First"}])
    except IntegrityError:
        dup = True
    if {"customers", "tickets"} <= names and dup:
        ok("The schema builds two tables; customers.name must be unique")
    else:
        todo("Step 1: the schema should build customers and tickets")
except Exception as err:  # noqa: BLE001
    todo(f"Step 1: the schema does not build: {err}")

# 2 - primary key
if list(records.primary_key.columns.keys()) == ["ticket_id"] and rejected({}, twice=True):
    ok("TODO 2: ticket_id is the primary key; duplicates are refused")
    results.append(True)
else:
    todo("TODO 2: make ticket_id the primary key (primary_key=True)")
    results.append(False)

# 3 - foreign key, not null
if rejected({"customer_id": 999}) and rejected({"customer_id": None}):
    ok("TODO 3: customer_id must point at a real customer and cannot be empty")
    results.append(True)
else:
    todo("TODO 3: ForeignKey(\"customers.customer_id\") and nullable=False on customer_id")
    results.append(False)

# 4 - not null
if rejected({"estimate_hours": None}) and rejected({"opened_on": None}):
    ok("TODO 4: estimate_hours and opened_on cannot be empty")
    results.append(True)
else:
    todo("TODO 4: nullable=False on estimate_hours and opened_on")
    results.append(False)

# 5 - check: not negative
if rejected({"estimate_hours": -1}):
    ok("TODO 5a: a negative estimate_hours is refused")
    results.append(True)
else:
    todo("TODO 5a: CheckConstraint(\"estimate_hours >= 0\", name=\"estimate_hours_not_negative\")")
    results.append(False)

# 6 - check: allowed statuses
if rejected({"status": "lost"}) and not rejected({}):
    ok("TODO 5b: only the allowed statuses are accepted")
    results.append(True)
else:
    todo("TODO 5b: CheckConstraint(\"status IN (...)\", name=\"status_allowed\")")
    results.append(False)

# 7 - real data loads, and a join works
if all(results):
    try:
        from app.load import load
        engine = get_engine(f"sqlite:///{Path(tempfile.mkdtemp()) / 'load.db'}")
        schema.metadata.create_all(engine)
        n_parties, n_rows = load(engine)
        with engine.connect() as conn:
            joined = conn.execute(
                select(parties.c.name, func.count())
                .select_from(records.join(parties))
                .group_by(parties.c.name)
            ).all()
        if n_rows == 30 and len(joined) == n_parties:
            ok(f"The data loads with every rule on: {n_parties} customers, {n_rows} tickets, and they join")
        else:
            todo(f"Step 6: loaded {n_rows} rows, expected 30")
    except Exception as err:  # noqa: BLE001
        todo(f"Step 6: loading the data failed: {err}")
else:
    todo("Step 6: load the real data (needs TODOs 2-5 first)")

print(f"\n{passed} of {total} checks passed.")
if passed == total:
    print("\nDone. Commit src/app/schema.py, database.py and load.py, then open the pull request.")
