# Module 12 | Day 6 | Reruns and recovery
"""Self-checker for the Module 12 lab: a rerunnable pipeline.

Run from the repository root:  uv run python check_pipeline.py
It works in a scratch folder with its own SQLite database; your db/dev.db is not touched.
"""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path.cwd()
EXPECTED = json.loads(r"""{"landing_rows": 57, "last_day": "2026-12-16", "days": ["2026-12-14", "2026-12-15", "2026-12-16"], "final": {"T-104": "in_progress", "T-110": "in_progress", "T-116": "in_progress", "T-122": "resolved", "T-126": "in_progress", "T-127": "in_progress"}, "distinct_ids": 27, "table_rows": 30, "other_status": "new", "new_id": "T-199"}""")
passed = 0
total = 7


def ok(msg):
    global passed
    passed += 1
    print(f"[PASS] {msg}")


def todo(msg):
    print(f"[TODO] {msg}")


def attempt(label, fn):
    try:
        return fn()
    except NotImplementedError as err:
        todo(f"{err}: {label}")
    except Exception as err:  # noqa: BLE001
        todo(f"{label}: {type(err).__name__}: {str(err).splitlines()[0] if str(err) else ''}")
    return None


print("Checking your pipeline\n")
try:
    import pandas as pd
    from sqlalchemy import select
    from app import pipeline as p
    from app import load as app_load
    from app.database import get_engine
    from app.schema import metadata
except Exception as err:  # noqa: BLE001
    print(f"[TODO] Step 1: {err}. Did you copy src/app/pipeline.py from the kit?")
    print(f"\n0 of {total} checks passed.")
    sys.exit(1)

LANDING = ROOT / "data/fixtures/tickets_api.csv"
DB_FILE = ROOT / app_load.DATA_FILE
if LANDING.exists() and len(pd.read_csv(LANDING)) == EXPECTED["landing_rows"] and DB_FILE.exists():
    ok(f"the landing file ({EXPECTED['landing_rows']} rows) and Module 7's loader are in place")
else:
    todo(f"Step 1: copy {p.LANDING} from the kit (it replaces Module 11's file)")
    print(f"\n{passed} of {total} checks passed.")
    sys.exit(1)

ID = p.ID
quiet = lambda *_: None


class Scratch:
    """A temporary folder with the landing file and a fresh database loaded by Module 7's loader."""

    def __enter__(self):
        self.dir = Path(tempfile.mkdtemp())
        (self.dir / p.LANDING).parent.mkdir(parents=True)
        shutil.copy(LANDING, self.dir / p.LANDING)
        self.engine = get_engine(f"sqlite:///{self.dir}/check.db")
        metadata.create_all(self.engine)
        app_load.load(self.engine, str(DB_FILE))
        os.chdir(self.dir)
        return self

    def rows(self):
        with self.engine.connect() as conn:
            return [tuple(r) for r in conn.execute(select(p.TABLE).order_by(p.TABLE.c[ID])).all()]

    def status_of(self, key):
        return {r[0]: r[4] for r in self.rows()}[key]

    def __exit__(self, *exc):
        os.chdir(ROOT)
        self.engine.dispose()
        shutil.rmtree(self.dir, ignore_errors=True)


# 2 - TODO 1
def check_latest():
    df = pd.read_csv(LANDING, dtype=str)
    day = df[df["updated_at"].str.startswith(EXPECTED["last_day"])]
    latest = p.latest_per_id(day)
    got = dict(zip(latest[ID], latest["status"]))
    if len(latest) != len(EXPECTED["final"]) or got != EXPECTED["final"]:
        return todo(f"TODO 1: {EXPECTED['last_day']} has {len(day)} rows for {len(EXPECTED['final'])} IDs; "
                    f"expected the newest version of each, got {got}")
    whole = p.latest_per_id(df)
    if len(whole) != EXPECTED["distinct_ids"] or list(whole[ID]) != sorted(whole[ID]):
        return todo(f"TODO 1: the whole landing file has {EXPECTED['distinct_ids']} IDs, sorted by ID; got {len(whole)}")
    ok(f"TODO 1: latest_per_id keeps the newest version: {len(day)} rows -> {len(latest)} on {EXPECTED['last_day']}")


attempt("latest_per_id", check_latest)


# 3 - TODO 2
def check_upsert():
    with Scratch() as s:
        before = s.rows()
        first = before[0]
        changed = {ID: first[0], p.PARTY_ID: first[1], p.NUM: first[2], p.DATE: first[3],
                   "status": EXPECTED["other_status"]}
        new_id = EXPECTED["new_id"]
        new = dict(changed, **{ID: new_id})
        with s.engine.begin() as conn:
            p.upsert_rows(conn, [changed, new])
        with s.engine.begin() as conn:
            p.upsert_rows(conn, [changed, new])
        after = s.rows()
        if len(after) != len(before) + 1:
            return todo(f"TODO 2: two upserts of 1 changed + 1 new row: expected {len(before) + 1} rows, got {len(after)}")
        if s.status_of(first[0]) != EXPECTED["other_status"]:
            return todo("TODO 2: an existing ID should be updated, not skipped")
        with s.engine.begin() as conn:
            if p.upsert_rows(conn, []) != 0:
                return todo("TODO 2: no rows should return 0")
    ok(f"TODO 2: upsert_rows updates {first[0]}, inserts {new_id} once, and the second run changes nothing")


attempt("upsert_rows", check_upsert)


# 4 - TODO 3
def check_step():
    with Scratch():
        state = {"date": "2026-12-01", "status": "running", "done": []}
        calls = []
        p.run_step(state, "extract", lambda: calls.append(1) or {"rows": 7}, quiet)
        p.run_step(state, "extract", lambda: calls.append(1) or {"rows": 7}, quiet)
        if calls != [1] or state.get("extract") != {"rows": 7} or state["done"] != ["extract"]:
            return todo("TODO 3: a step should run once, store its result, and be skipped when done")
        if not p.state_path("2026-12-01").exists():
            return todo("TODO 3: save_state after each step, so a crash later keeps the checkpoint")
        try:
            p.run_step(state, "load", lambda: 1 / 0, quiet)
            return todo("TODO 3: let a failing step's exception go up")
        except ZeroDivisionError:
            pass
        if "load" in state["done"]:
            return todo("TODO 3: a step that failed must not be marked done")
    ok("TODO 3: run_step runs a step once, saves the checkpoint, and never marks a failure done")


attempt("run_step", check_step)


# 5 - TODO 4
def check_recovery():
    day = EXPECTED["last_day"]
    with Scratch() as s:
        before = s.rows()
        code = p.run_pipeline(day, s.engine, fail_at="load", log=quiet)
        state = p.load_state(day)
        if code != 1 or state.get("status") != "failed" or state.get("failed_step") != "load":
            return todo(f"TODO 4: a crash in load should return 1 and save status failed, failed_step load; got {code}, {state.get('status')}")
        if s.rows() != before:
            return todo("TODO 4: after a crash in load the table must be unchanged (one transaction)")
        lines = []
        code = p.run_pipeline(day, s.engine, log=lines.append)
        if code != 0 or p.load_state(day)["status"] != "success":
            return todo(f"TODO 4: the rerun should succeed and return 0; got {code}")
        if not any("extract: done before, skipped" in l for l in lines):
            return todo("TODO 4: the rerun should resume: extract and transform skipped")
        got = {k: s.status_of(k) for k in EXPECTED["final"]}
        if got != EXPECTED["final"]:
            return todo(f"TODO 4: after the rerun expected {EXPECTED['final']}, got {got}")
    ok("TODO 4: a crash in load changes nothing and is recorded; the rerun resumes from load and succeeds")


attempt("run_pipeline", check_recovery)


# 6 - TODO 5
def check_backfill():
    with Scratch() as s:
        results = p.backfill(EXPECTED["days"][0], EXPECTED["days"][-1], s.engine, log=quiet)
        if results != [(d, 0) for d in EXPECTED["days"]]:
            return todo(f"TODO 5: expected {[(d, 0) for d in EXPECTED['days']]}, got {results}")
        first = s.rows()
        if len(first) != EXPECTED["table_rows"]:
            return todo(f"TODO 5: after the backfill the table should have {EXPECTED['table_rows']} rows, got {len(first)}")
        p.backfill(EXPECTED["days"][0], EXPECTED["days"][-1], s.engine, force=True, log=quiet)
        if s.rows() != first:
            return todo("TODO 5: running the backfill again must give exactly the same table")
        stop = p.backfill(EXPECTED["days"][0], "2026-12-01", s.engine, log=quiet)
        if stop:
            return todo("TODO 5: a start after the end means nothing to run")
    ok(f"TODO 5: backfill runs {len(EXPECTED['days'])} days in order; a second backfill changes nothing")


attempt("backfill", check_backfill)


# 7 - reruns are safe end to end
def check_rerun():
    with Scratch() as s:
        p.backfill(EXPECTED["days"][0], EXPECTED["days"][-1], s.engine, log=quiet)
        snapshot = s.rows()
        for d in EXPECTED["days"]:
            p.run_pipeline(d, s.engine, force=True, log=quiet)
        p.run_pipeline(EXPECTED["last_day"], s.engine, force=True, log=quiet)
        if s.rows() != snapshot:
            return todo("rerunning any day, any number of times, must leave the table the same")
        if not (Path("reports") / f"pipeline_{EXPECTED['last_day']}.json").exists():
            return todo("the report step should write reports/pipeline_<date>.json")
    ok(f"Reruns are safe: every day again, and the last day twice: the same {len(snapshot)} rows")


attempt("reruns", check_rerun)

print(f"\n{passed} of {total} checks passed.")
if passed == total:
    print("\nDone. Run the backfill on your own database, commit (not state/ or data/stage/), and open the pull request.")
sys.exit(0 if passed == total else 1)
