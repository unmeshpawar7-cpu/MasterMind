"""Run the ticket pipeline end to end, record every run, and recover from failures.

Stages: extract -> validate (clean, duplicates, contract, business rules, quality gate) -> load -> reconcile.

Usage (from the repository root, with the database migrated):
    uv run python -m app.etl run data/inbox/tickets_2026-12-13.csv
    uv run python -m app.etl run data/landing/tickets_api.csv               an API extract landed by app.pull
    uv run python -m app.etl run data/tickets.json
    uv run python -m app.etl run data/raw/tickets_batch_2026-12-15.csv --strict --as-of 2026-12-15T09:00:00
    uv run python -m app.etl run <source> --force          process it again although this content was loaded
    uv run python -m app.etl run <source> --fail-at load   practise a crash (the load writes nothing)
    uv run python -m app.etl resume <run_id>               continue a failed run from its checkpoint
    uv run python -m app.etl runs                          the latest runs
    uv run python -m app.etl show <run_id>                 one run: counts, quality and rejected rows
Exit code: 0 = succeeded or skipped, 1 = blocked or failed.
"""
import argparse
import logging
import time
from datetime import timedelta
from pathlib import Path

import pandas as pd
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError

from app.database import get_engine
from app.etl import stages, store
from app.sources import file_checksum

STAGES = ("extract", "validate", "load", "reconcile")
STAGE_ROOT = Path("data/stage/runs")      # each run's checkpoint files: raw.csv, accepted.csv
LOAD_ATTEMPTS = 3
RETRY_DELAY_SECONDS = 0.5
RESUMABLE = ("failed", "running")          # running = the process died before it could record the failure
log = logging.getLogger("app.etl")


class SimulatedFailure(RuntimeError):
    """--fail-at: a crash on purpose, to practise recovery."""


class StageError(RuntimeError):
    """A stage found something it cannot go on with."""


class Run:
    """One pipeline run: executes the stages it has not finished yet and records each step in pipeline_runs."""

    def __init__(self, engine: Engine, run_id: int, *, as_of: str | None = None, fail_at: str | None = None,
                 sleep=time.sleep):
        self.engine, self.run_id, self.fail_at, self.sleep = engine, run_id, fail_at, sleep
        self.as_of = pd.Timestamp(as_of) if as_of else pd.Timestamp.now()
        self.record = self.fetch()
        self.entries = list(self.record["log"])
        self.folder = STAGE_ROOT / f"run_{run_id}"

    def fetch(self) -> dict:
        with self.engine.connect() as conn:
            return store.get_run(conn, self.run_id)

    def entry(self, stage: str, message: str) -> dict:
        log.info("run %s %s: %s", self.run_id, stage, message)
        return {"at": store.now_utc().isoformat(timespec="seconds"), "stage": stage, "message": message}

    def note(self, stage: str, message: str) -> None:
        self.entries.append(self.entry(stage, message))

    def save(self, **values) -> None:
        with self.engine.begin() as conn:
            store.update_run(conn, self.run_id, log=self.entries, **values)
        self.record.update(values)

    def execute(self) -> dict:
        done = list(self.record["completed_stages"])
        self.note("run", f"resuming after {', '.join(done)}" if done else "started")
        self.save(status="running", failed_stage=None, error=None)
        for stage in STAGES:
            if stage in done:
                continue
            try:
                if self.fail_at == stage and stage != "load":
                    raise SimulatedFailure(f"simulated failure in {stage}")
                outcome = getattr(self, stage)()
            except Exception as err:  # noqa: BLE001 - any failure is recorded, then the run stops
                self.note(stage, f"failed: {err}")
                self.save(status="failed", failed_stage=stage, error=str(err), finished_at=store.now_utc(),
                          failed=self.record["accepted"] if stage == "load" else 0)
                return self.fetch()
            done.append(stage)
            failures = outcome.pop("gate_failures", None)
            self.save(completed_stages=done, **outcome)
            if failures:
                self.note(stage, "quality gate failed, nothing loaded: " + "; ".join(failures))
                self.save(status="blocked", error="quality gate: " + "; ".join(failures),
                          finished_at=store.now_utc())
                return self.fetch()
        self.note("run", "succeeded")
        self.save(status="succeeded", failed=0, finished_at=store.now_utc())
        return self.fetch()

    # ------------------------------------------------------------ stages

    def extract(self) -> dict:
        """Read the source as text and keep a copy, so later stages never read the source again."""
        path = Path(self.record["source_name"])
        if file_checksum(path) != self.record["source_checksum"]:
            raise StageError(f"{path} changed since the run started; start a new run instead")
        raw = stages.read_source(path, self.record["source_kind"])
        self.folder.mkdir(parents=True, exist_ok=True)
        raw.to_csv(self.folder / "raw.csv", index=False)
        self.note("extract", f"{len(raw)} rows read from {path.as_posix()}")
        return {"records_read": len(raw)}

    def validate(self) -> dict:
        """Clean, set duplicates aside, check the contract and the business rules, then apply the quality gate."""
        raw = pd.read_csv(self.folder / "raw.csv", dtype=str, keep_default_na=False)
        raw[stages.ROW] = raw[stages.ROW].astype(int)
        batch, duplicates = stages.find_duplicates(stages.clean(raw))
        good, broken = stages.check_contract(batch)
        with self.engine.connect() as conn:
            statuses = store.current_statuses(conn, good["ticket_id"].tolist())
        accepted, refused = stages.business_rules(good, statuses)
        metrics = stages.quality(batch, good, self.as_of, bool(self.record["strict"]))
        with self.engine.begin() as conn:
            store.replace_rejections(conn, self.run_id, stages.with_raw(duplicates + broken + refused, raw))
        accepted[["ticket_id", "customer", "estimate_hours", "opened_on", "status"]].to_csv(
            self.folder / "accepted.csv", index=False, date_format="%Y-%m-%d")
        self.note("validate", f"{len(duplicates)} duplicates, {len(broken)} broke the contract, "
                              f"{len(refused)} broke a business rule, {len(accepted)} accepted")
        return {"duplicates": len(duplicates), "rejected": len(broken) + len(refused), "accepted": len(accepted),
                "metrics": metrics, "gate_failures": metrics["gate_failures"]}

    def accepted_rows(self) -> list[dict]:
        df = pd.read_csv(self.folder / "accepted.csv", dtype=str, keep_default_na=False)
        return [{**r, "estimate_hours": float(r["estimate_hours"]), "opened_on": store.as_date(r["opened_on"])}
                for r in df.to_dict(orient="records")]

    def load(self) -> dict:
        """Upsert in ONE transaction, retried on transient database errors: a retry never doubles anything.

        Loads take a lock first, and the stage is marked done in the same transaction as the data, so a crash
        right after the commit can never make a resumed run load (or count) the rows a second time.
        """
        rows = self.accepted_rows()
        attempts = self.record["load_attempts"]
        done = [*self.record["completed_stages"], "load"]
        for attempt in range(1, LOAD_ATTEMPTS + 1):
            attempts += 1
            self.save(load_attempts=attempts)
            try:
                with self.engine.begin() as conn:
                    store.lock_loads(conn, self.run_id)
                    counts = store.apply_rows(conn, rows, self.run_id)
                    if self.fail_at == "load":
                        raise SimulatedFailure("simulated crash before commit; nothing was written")
                    entries = [*self.entries, self.entry("load", f"{counts['inserted']} inserted, "
                                                         f"{counts['updated']} updated, {counts['unchanged']} unchanged")]
                    store.update_run(conn, self.run_id, log=entries, completed_stages=done, **counts)
            except OperationalError as err:
                if attempt == LOAD_ATTEMPTS:
                    raise
                self.note("load", f"attempt {attempt} hit a database error ({err.orig}); retrying")
                self.sleep(RETRY_DELAY_SECONDS * attempt)
                continue
            self.entries = entries
            self.record.update(completed_stages=done, **counts)
            return counts
        raise StageError("load did not finish")   # unreachable: the loop returns or raises

    def reconcile(self) -> dict:
        """Compare what was accepted with what the tickets table now holds."""
        with self.engine.connect() as conn:
            result = store.reconcile(conn, self.accepted_rows())
        metrics = {**(self.record["metrics"] or {}), "reconciliation": result}
        if result["mismatches"]:
            self.save(metrics=metrics)
            raise StageError(f"{len(result['mismatches'])} mismatch(es), first: {result['mismatches'][0]}")
        self.note("reconcile", f"all {result['checked']} accepted rows match the database")
        return {"metrics": metrics}


def start_run(source: str | Path, engine: Engine | None = None, *, kind: str | None = None, strict: bool = False,
              force: bool = False, as_of: str | None = None, fail_at: str | None = None,
              triggered_by: int | None = None, sleep=time.sleep) -> dict:
    """Record and execute a run. The same content already loaded is skipped (and recorded) unless force."""
    engine = engine or get_engine()
    path = Path(source)
    kind = kind or stages.detect_kind(path)
    checksum = file_checksum(path)
    with engine.begin() as conn:
        previous = None if force else store.last_success_with(conn, checksum)
        run_id = store.create_run(conn, kind=kind, name=path.as_posix(), checksum=checksum, strict=strict,
                                  triggered_by=triggered_by)
        if previous:
            store.update_run(conn, run_id, status="skipped", finished_at=store.now_utc(), log=[{
                "at": store.now_utc().isoformat(timespec="seconds"), "stage": "run",
                "message": f"same content as run {previous}; nothing to do (force processes it again)"}])
    if previous:
        with engine.connect() as conn:
            return store.get_run(conn, run_id)
    return Run(engine, run_id, as_of=as_of, fail_at=fail_at, sleep=sleep).execute()


def resume_run(run_id: int, engine: Engine | None = None, *, as_of: str | None = None,
               fail_at: str | None = None, quiet_for: timedelta | None = None, sleep=time.sleep) -> dict:
    """Continue a failed run from the first stage it did not finish.

    quiet_for: refuse a run still marked running that showed progress within this time (it may be working)."""
    engine = engine or get_engine()
    with engine.connect() as conn:
        record = store.get_run(conn, run_id)
    if record is None:
        raise LookupError(f"there is no run {run_id}")
    if record["status"] not in RESUMABLE:
        raise ValueError(f"run {run_id} is {record['status']}; only a failed run can be resumed")
    if record["status"] == "running" and quiet_for is not None and not store.is_stale(record, quiet_for):
        raise ValueError(f"run {run_id} may still be working; it can be resumed after "
                         f"{int(quiet_for.total_seconds() // 60)} minutes without progress")
    with engine.begin() as conn:
        if not store.claim_run(conn, run_id, record["status"]):
            raise ValueError(f"run {run_id} was just resumed by someone else")
    return Run(engine, run_id, as_of=as_of, fail_at=fail_at, sleep=sleep).execute()


# ---------------------------------------------------------------- command line

def describe(run: dict) -> str:
    return (f"run {run['run_id']} {run['status']}: {run['records_read']} read, {run['duplicates']} duplicates, "
            f"{run['rejected']} rejected, {run['accepted']} accepted -> {run['inserted']} inserted, "
            f"{run['updated']} updated, {run['unchanged']} unchanged"
            + (f"\n  {run['error']}" if run["error"] else ""))


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run")
    run.add_argument("source")
    run.add_argument("--kind", choices=["csv", "json", "api"])
    run.add_argument("--strict", action="store_true", help="the full course quality gate (25 rows, 24 h fresh)")
    run.add_argument("--force", action="store_true")
    run.add_argument("--as-of", default=None, help="the time freshness is measured against")
    run.add_argument("--fail-at", choices=STAGES)
    resume = sub.add_parser("resume")
    resume.add_argument("run_id", type=int)
    sub.add_parser("runs")
    show = sub.add_parser("show")
    show.add_argument("run_id", type=int)
    args = parser.parse_args(argv)
    engine = get_engine()

    if args.command in ("run", "resume"):
        try:
            result = (start_run(args.source, engine, kind=args.kind, strict=args.strict, force=args.force,
                                as_of=args.as_of, fail_at=args.fail_at) if args.command == "run"
                      else resume_run(args.run_id, engine))
        except (FileNotFoundError, LookupError, ValueError) as err:
            print(f"not run: {err}")
            return 1
        print(describe(result))
        return 0 if result["status"] in ("succeeded", "skipped") else 1

    with engine.connect() as conn:
        if args.command == "runs":
            rows, total = store.list_runs(conn, limit=20)
            print(f"{total} run(s); latest first" if rows else "no runs yet")
            for r in rows:
                print(f"  {r['run_id']:>4}  {r['status']:<9} {r['started_at']:%Y-%m-%d %H:%M}  {r['source_name']}  "
                      f"read {r['records_read']}, +{r['inserted']} ~{r['updated']} ={r['unchanged']}, "
                      f"rejected {r['rejected']}, duplicates {r['duplicates']}")
            return 0
        record = store.get_run(conn, args.run_id)
        if record is None:
            print(f"there is no run {args.run_id}")
            return 1
        rejections, total = store.list_rejections(conn, args.run_id, limit=20)
    print(describe(record))
    for entry in record["log"]:
        print(f"  {entry['at']}  {entry['stage']:<9} {entry['message']}")
    print(f"rejected rows: {total}")
    for r in rejections:
        print(f"  row {r['row_number']:>3}  {r['ticket_id'] or '-':<6} {r['kind']:<13} {r['reason']}")
    return 0
