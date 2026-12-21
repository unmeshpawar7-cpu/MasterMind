# Module 7 | Day 4 | Alembic migrations
"""Self-checker for the Module 7 Day 4 lab: Alembic migrations.

Run from the repository root:  uv run python check_migrations.py
It never touches your own database: it migrates a temporary SQLite file.
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path.cwd()
passed = 0
total = 7
INDEX = "ix_tickets_status_opened_on"


def ok(msg):
    global passed
    passed += 1
    print(f"[PASS] {msg}")


def todo(msg):
    print(f"[TODO] {msg}")


def run_alembic(db_url, *args):
    env = dict(os.environ, DATABASE_URL=db_url)
    proc = subprocess.run([sys.executable, "-m", "alembic", *args], cwd=ROOT, env=env,
                          capture_output=True, text=True)
    return proc.returncode, (proc.stdout + proc.stderr).strip()


print("Checking your migrations\n")

# 1 - Alembic is set up
try:
    import alembic  # noqa: F401
    from sqlalchemy import inspect, insert, text
    from sqlalchemy.exc import IntegrityError
    from app.database import get_engine
except Exception as err:  # noqa: BLE001
    print(f"[TODO] Step 1: {err}. Did you run: uv add alembic \"psycopg[binary]\" ?")
    print(f"\n0 of {total} checks passed.")
    sys.exit(1)
if (ROOT / "alembic.ini").exists() and (ROOT / "migrations" / "env.py").exists():
    ok("Alembic is installed and set up (alembic.ini, migrations/env.py)")
else:
    todo("Step 1: copy alembic.ini and the migrations/ folder from the kit")

# 2 - a first migration that creates both tables
versions = sorted((ROOT / "migrations" / "versions").glob("*.py"))
texts = [p.read_text(encoding="utf-8") for p in versions]
creates = [t for t in texts if "create_table('customers'" in t.replace('"', "'") and "create_table('tickets'" in t.replace('"', "'")]
if creates:
    ok(f"A migration creates customers and tickets ({len(versions)} migration file(s))")
else:
    todo("TODO 1: uv run alembic revision --autogenerate -m \"create customers and tickets\"")

# 3 - a fresh database migrates to head, keeps the rules, and takes the data
tmp = Path(tempfile.mkdtemp())
url = f"sqlite:///{tmp / 'check.db'}"
code, out = run_alembic(url, "upgrade", "head")
engine = get_engine(url)
tables = set(inspect(engine).get_table_names())
step3 = False
if code == 0 and {"customers", "tickets"} <= tables:
    try:
        from app.load import load
        _, n_rows = load(engine)
        refused = False
        try:
            with engine.begin() as conn:
                conn.execute(text("UPDATE tickets SET status = 'lost'"))
        except IntegrityError:
            refused = True
        if n_rows == 30 and refused:
            ok("alembic upgrade head builds a fresh database; the rules hold; 30 rows load")
            step3 = True
        else:
            todo("TODO 2: the migrated tables lost a rule (check the CHECK constraints in the migration)")
    except Exception as err:  # noqa: BLE001
        todo(f"TODO 2: loading into the migrated database failed: {err}")
else:
    last = out.splitlines()[-1] if out else "no tables"
    todo(f"TODO 2: alembic upgrade head on a fresh database failed: {last}")

# 4 - the notes column: added later, optional
cols = {c["name"]: c for c in inspect(engine).get_columns("tickets")} if "tickets" in tables else {}
later = [t for t in texts if "notes" in t and t not in creates]
if "notes" in cols and cols["notes"]["nullable"] and later:
    ok("TODO 3: notes was added by a second migration, and it is optional (old inserts still work)")
else:
    todo("TODO 3: add notes (Text, nullable=True) in schema.py, then a second autogenerate migration")

# 5 - the index exists and the plan uses it
idx = [i for i in inspect(engine).get_indexes("tickets")] if "tickets" in tables else []
names = {i["name"]: i["column_names"] for i in idx}
if names.get(INDEX) == ["status", "opened_on"]:
    from app.plan import plan
    lines = plan(engine=engine)
    if any(INDEX in line for line in lines):
        ok(f"TODO 4: {INDEX} exists and the query plan uses it")
    else:
        todo(f"TODO 4: the index exists but the plan does not use it: {lines}")
else:
    todo(f"TODO 4: add Index(\"{INDEX}\", ...status, ...opened_on) and migrate")

# 6 - reversible
code_down, out_down = run_alembic(url, "downgrade", "base")
left = set(inspect(get_engine(url)).get_table_names()) - {"alembic_version"}
code_up, out_up = run_alembic(url, "upgrade", "head")
if code_down == 0 and not left and code_up == 0 and versions:
    ok("Every migration can be undone: downgrade base, then upgrade head again")
else:
    todo("Step 5: alembic downgrade base and upgrade head must both work")

# 7 - schema.py and the migrations agree
code, out = run_alembic(url, "check")
if code == 0 and step3:
    ok("alembic check: schema.py and the migrations agree")
else:
    last = out.splitlines()[-1] if out else ""
    todo(f"Step 6: alembic check found a difference: {last}")

print(f"\n{passed} of {total} checks passed.")
if passed == total:
    print("\nDone. Commit schema.py and migrations/, then open the pull request.")
