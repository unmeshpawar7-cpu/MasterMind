# Module 12 | Day 6 | Reruns and recovery
"""A rerunnable daily pipeline: landing -> extract -> transform -> load (upsert) -> report.

Usage (from the repository root, with the database migrated and loaded as in Module 7):
    uv run python -m app.pipeline run --date 2026-12-16             one day; resumes after a failure
    uv run python -m app.pipeline run --date 2026-12-16 --force     run every step again
    uv run python -m app.pipeline run --date 2026-12-16 --fail-at load    practise a crash
    uv run python -m app.pipeline backfill --start 2026-12-14 --end 2026-12-16
    uv run python -m app.pipeline status
Exit code 0 = success, 1 = a step failed (a scheduler can see this and alert or retry).
"""
import argparse
import json
import sys
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
from sqlalchemy import Integer, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.engine import Connection, Engine

from app.batch import run
from app.database import get_engine
from app.schema import customers as PARTY_TABLE
from app.schema import tickets as TABLE

LANDING = Path("data/landing/tickets_api.csv")
STAGE = Path("data/stage")
RUNS = Path("state/runs")
REPORTS = Path("reports")
STEPS = ["extract", "transform", "load", "report"]
ID, PARTY, NUM, DATE = "ticket_id", "customer", "estimate_hours", "opened_on"
PARTY_ID = "customer_id"
NUM_TYPE = int if isinstance(TABLE.c[NUM].type, Integer) else float


# ---------------------------------------------------------------- idempotent steps

def latest_per_id(df: pd.DataFrame) -> pd.DataFrame:
    """One row per ID: the version with the newest updated_at."""
    # TODO 1: sort by updated_at, then keep the last row for each ID (drop_duplicates with
    #         subset=[ID], keep="last"). Return it sorted by ID, with a fresh index.
    latest = df.sort_values("updated_at", kind="stable").drop_duplicates(subset=[ID], keep="last")
    return latest.sort_values(ID).reset_index(drop=True)


def dialect_insert(conn: Connection):
    """INSERT ... ON CONFLICT is written the same way for SQLite and PostgreSQL."""
    return pg_insert if conn.dialect.name == "postgresql" else sqlite_insert


def upsert_parties(conn: Connection, names: list[str]) -> dict[str, int]:
    """Add names not seen before (do nothing for known ones); return {name: id}."""
    if names:
        stmt = dialect_insert(conn)(PARTY_TABLE).on_conflict_do_nothing(index_elements=["name"])
        conn.execute(stmt, [{"name": n} for n in names])
    return dict(conn.execute(select(PARTY_TABLE.c.name, PARTY_TABLE.c[PARTY_ID])).all())


def upsert_rows(conn: Connection, rows: list[dict]) -> int:
    """Insert new IDs, update existing ones: the same rows twice give the same table."""
    # TODO 2: if there are no rows, return 0. Otherwise:
    #   stmt = dialect_insert(conn)(TABLE)
    #   stmt = stmt.on_conflict_do_update(index_elements=[ID],
    #            set_={c: stmt.excluded[c] for c in (PARTY_ID, NUM, DATE, "status")})
    #   conn.execute(stmt, rows); return len(rows)
    if not rows:
        return 0
    stmt = dialect_insert(conn)(TABLE)
    stmt = stmt.on_conflict_do_update(
        index_elements=[ID], set_={c: stmt.excluded[c] for c in (PARTY_ID, NUM, DATE, "status")})
    conn.execute(stmt, rows)
    return len(rows)


def stage_dir(run_date: str) -> Path:
    path = STAGE / run_date
    path.mkdir(parents=True, exist_ok=True)
    return path


def extract(run_date: str) -> dict:
    """The landing rows that changed on run_date, saved as this run's input."""
    landing = pd.read_csv(LANDING, dtype=str)
    part = landing[landing["updated_at"].str.startswith(run_date)]
    part.to_csv(stage_dir(run_date) / "extracted.csv", index=False)
    return {"rows": len(part)}


def transform(run_date: str) -> dict:
    """Keep the newest version of each record."""
    part = pd.read_csv(stage_dir(run_date) / "extracted.csv", dtype=str)
    latest = latest_per_id(part)
    latest.to_csv(stage_dir(run_date) / "transformed.csv", index=False)
    return {"rows": len(latest)}


def load(run_date: str, engine: Engine | None = None, fail_at: str | None = None) -> dict:
    """Upsert the run's rows in ONE transaction: all of them, or none."""
    engine = engine or get_engine()
    df = pd.read_csv(stage_dir(run_date) / "transformed.csv", dtype=str)
    with engine.begin() as conn:
        ids = upsert_parties(conn, sorted(df[PARTY].unique()))
        rows = [{ID: r[ID], PARTY_ID: ids[r[PARTY]], NUM: NUM_TYPE(float(r[NUM])),
                 DATE: date.fromisoformat(r[DATE]), "status": r["status"]} for _, r in df.iterrows()]
        half = len(rows) // 2
        upsert_rows(conn, rows[:half])
        if fail_at == "load":
            raise RuntimeError(f"simulated crash after {half} of {len(rows)} rows")
        upsert_rows(conn, rows[half:])
        total = conn.execute(select(func.count()).select_from(TABLE)).scalar_one()
    return {"rows": len(rows), "table_rows": total}


def report(run_date: str, state: dict) -> dict:
    REPORTS.mkdir(exist_ok=True)
    path = REPORTS / f"pipeline_{run_date}.json"
    path.write_text(json.dumps({k: state.get(k) for k in ("date", "extract", "transform", "load")}, indent=2),
                    encoding="utf-8")
    return {"file": str(path)}


# ---------------------------------------------------------------- checkpoints and recovery

def state_path(run_date: str) -> Path:
    return RUNS / f"{run_date}.json"


def load_state(run_date: str) -> dict:
    path = state_path(run_date)
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"date": run_date, "status": "new", "done": []}


def save_state(state: dict) -> None:
    RUNS.mkdir(parents=True, exist_ok=True)
    state_path(state["date"]).write_text(json.dumps(state, indent=2), encoding="utf-8")


def run_step(state: dict, name: str, fn, log=print) -> None:
    """Run one step unless the checkpoint says it is done; mark it done only after it succeeds."""
    # TODO 3: if name is already in state["done"], log(f"  {name}: done before, skipped") and return.
    #         Otherwise result = fn(); store it as state[name] = result; append name to
    #         state["done"]; save_state(state); log(f"  {name}: {result}").
    #         If fn() raises, do nothing else: the exception goes up and the step stays not done.
    if name in state["done"]:
        log(f"  {name}: done before, skipped")
        return
    result = fn()
    state[name] = result
    state["done"].append(name)
    save_state(state)
    log(f"  {name}: {result}")


def run_pipeline(run_date: str, engine: Engine | None = None, force: bool = False,
                 fail_at: str | None = None, log=print) -> int:
    """Run (or resume) one day. Returns 0 on success, 1 on failure, like a command's exit code."""
    run_date = date.fromisoformat(run_date).isoformat()
    state = {"date": run_date, "status": "new", "done": []} if force else load_state(run_date)
    if state["status"] == "success":
        log(f"{run_date}: already succeeded, nothing to do (use --force to run it again)")
        return 0
    log(f"{run_date}: {'resuming after ' + str(state['done']) if state['done'] else 'starting'}")
    steps = {
        "extract": lambda: extract(run_date),
        "transform": lambda: transform(run_date),
        "load": lambda: load(run_date, engine, fail_at),
        "report": lambda: report(run_date, state),
    }
    # TODO 4: set state["status"] = "running" and remove any old "error" (state.pop("error", None)).
    #   Run every step in STEPS order with run_step(state, name, steps[name], log).
    #   If a step raises: state["status"] = "failed", state["failed_step"] = name,
    #   state["error"] = str(error); save_state(state); log(f"{run_date}: FAILED in {name}: {error}");
    #   return 1. After all steps: state["status"] = "success", remove "failed_step",
    #   save_state(state); log(f"{run_date}: SUCCESS"); return 0.
    state["status"] = "running"
    state.pop("error", None)
    for name in STEPS:
        try:
            run_step(state, name, steps[name], log)
        except Exception as error:  # noqa: BLE001 - record any failure, then report it
            state.update(status="failed", failed_step=name, error=str(error))
            save_state(state)
            log(f"{run_date}: FAILED in {name}: {error}")
            return 1
    state["status"] = "success"
    state.pop("failed_step", None)
    save_state(state)
    log(f"{run_date}: SUCCESS")
    return 0


def backfill(start: str, end: str, engine: Engine | None = None, force: bool = False,
             log=print) -> list[tuple[str, int]]:
    """Run every day from start to end (both included), oldest first; stop at the first failure."""
    # TODO 5: day = date.fromisoformat(start); while day <= date.fromisoformat(end):
    #   code = run_pipeline(day.isoformat(), engine, force=force, log=log); add (day.isoformat(), code)
    #   to a results list; stop (break) if code is not 0; day += timedelta(days=1). Return the list.
    results = []
    day, last = date.fromisoformat(start), date.fromisoformat(end)
    while day <= last:
        code = run_pipeline(day.isoformat(), engine, force=force, log=log)
        results.append((day.isoformat(), code))
        if code != 0:
            break
        day += timedelta(days=1)
    return results


def status(log=print) -> None:
    files = sorted(RUNS.glob("*.json"))
    if not files:
        log("no runs yet")
    for path in files:
        s = json.loads(path.read_text(encoding="utf-8"))
        extra = f"  failed in {s['failed_step']}: {s['error']}" if s["status"] == "failed" else ""
        log(f"{s['date']}  {s['status']:<8} done: {', '.join(s['done']) or '-'}{extra}")


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] in ("--file", "--as-of", "--worklogs", "demo"):
        from app import batch
        return batch.main(argv)
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run")
    run.add_argument("--date", required=True)
    run.add_argument("--force", action="store_true")
    run.add_argument("--fail-at", choices=STEPS)
    fill = sub.add_parser("backfill")
    fill.add_argument("--start", required=True)
    fill.add_argument("--end", required=True)
    fill.add_argument("--force", action="store_true")
    sub.add_parser("status")
    args = parser.parse_args(argv)
    if args.command == "run":
        return run_pipeline(args.date, force=args.force, fail_at=args.fail_at)
    if args.command == "backfill":
        results = backfill(args.start, args.end, force=args.force)
        print("backfill: " + ", ".join(f"{d} {'ok' if c == 0 else 'FAILED'}" for d, c in results))
        return 0 if results and all(c == 0 for _, c in results) else 1
    status()
    return 0


if __name__ == "__main__":
    sys.exit(main())
