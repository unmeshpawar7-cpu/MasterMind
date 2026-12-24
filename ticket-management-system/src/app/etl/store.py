"""The pipeline's SQL: run records, rejected rows, and loading accepted rows into the tickets the app uses.

Loading reuses the course upserts (Module 12: INSERT ... ON CONFLICT) and the app's activity log, so a change the
pipeline makes shows up in the ticket's history like any other change.
"""
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import delete, func, insert, select, text, update
from sqlalchemy.engine import Connection

from app.api.repositories import activity as activity_repo
from app.pipeline import NUM_TYPE, upsert_parties, upsert_rows
from app.reconcile import normalise_name
from app.schema import RUN_STATUSES, customers, pipeline_rejections, pipeline_runs, tickets, users

LOADED_FIELDS = ("customer", "estimate_hours", "opened_on", "status")
ESTIMATE_DECIMALS = tickets.c.estimate_hours.type.scale    # the column keeps one decimal
CHUNK = 500                                                  # IDs per IN (...) list
LOAD_LOCK_KEY = 7_204_318_115                                # any constant; shared by every pipeline load
SUMMED = ("records_read", "duplicates", "rejected", "accepted", "inserted", "updated", "unchanged", "failed")


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------- runs

def create_run(conn: Connection, *, kind: str, name: str, checksum: str, strict: bool,
               triggered_by: int | None) -> int:
    result = conn.execute(insert(pipeline_runs).values(
        source_kind=kind, source_name=name, source_checksum=checksum, strict=strict,
        completed_stages=[], log=[], triggered_by=triggered_by))
    return result.inserted_primary_key[0]


def lock_loads(conn: Connection, run_id: int) -> None:
    """Hold the load lock until this transaction ends, so two runs never compare against the same "before".

    PostgreSQL: a transaction-scoped advisory lock. SQLite: writing first takes the database's write lock, which
    a second writer waits for (up to the driver's busy timeout) instead of reading data that is about to change.
    """
    if conn.dialect.name == "postgresql":
        conn.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": LOAD_LOCK_KEY})
    else:
        conn.execute(update(pipeline_runs).where(pipeline_runs.c.run_id == run_id)
                     .values(load_attempts=pipeline_runs.c.load_attempts))


def update_run(conn: Connection, run_id: int, **values) -> None:
    conn.execute(update(pipeline_runs).where(pipeline_runs.c.run_id == run_id).values(**values))


def _runs_select():
    return (select(pipeline_runs, users.c.username.label("triggered_by_username"))
            .select_from(pipeline_runs.outerjoin(users, users.c.user_id == pipeline_runs.c.triggered_by)))


def get_run(conn: Connection, run_id: int) -> dict | None:
    row = conn.execute(_runs_select().where(pipeline_runs.c.run_id == run_id)).mappings().first()
    return dict(row) if row else None


def list_runs(conn: Connection, *, status: str | None = None, limit: int = 20,
              offset: int = 0) -> tuple[list[dict], int]:
    where = [pipeline_runs.c.status == status] if status else []
    total = conn.execute(select(func.count()).select_from(pipeline_runs).where(*where)).scalar_one()
    rows = conn.execute(_runs_select().where(*where).order_by(pipeline_runs.c.run_id.desc())
                        .limit(limit).offset(offset)).mappings().all()
    return [dict(r) for r in rows], total


def last_success_with(conn: Connection, checksum: str) -> int | None:
    """The latest succeeded run that loaded exactly this content, if any."""
    return conn.execute(select(pipeline_runs.c.run_id)
                        .where(pipeline_runs.c.source_checksum == checksum, pipeline_runs.c.status == "succeeded")
                        .order_by(pipeline_runs.c.run_id.desc()).limit(1)).scalar()


def loaded_checksums(conn: Connection) -> dict[str, int]:
    """{checksum: latest succeeded run_id}, to show which sources are already loaded."""
    rows = conn.execute(select(pipeline_runs.c.source_checksum, func.max(pipeline_runs.c.run_id))
                        .where(pipeline_runs.c.status == "succeeded")
                        .group_by(pipeline_runs.c.source_checksum)).all()
    return dict(rows)


# ---------------------------------------------------------------- rejected rows

def replace_rejections(conn: Connection, run_id: int, rows: list[dict]) -> None:
    """The run's rejected rows (a resumed validate stage writes them again, never twice)."""
    conn.execute(delete(pipeline_rejections).where(pipeline_rejections.c.run_id == run_id))
    if rows:
        conn.execute(insert(pipeline_rejections), [{**r, "run_id": run_id} for r in rows])


def list_rejections(conn: Connection, run_id: int, *, kind: str | None = None, limit: int = 50,
                    offset: int = 0) -> tuple[list[dict], int]:
    where = [pipeline_rejections.c.run_id == run_id] + ([pipeline_rejections.c.kind == kind] if kind else [])
    total = conn.execute(select(func.count()).select_from(pipeline_rejections).where(*where)).scalar_one()
    rows = conn.execute(select(pipeline_rejections).where(*where)
                        .order_by(pipeline_rejections.c.row_number, pipeline_rejections.c.rejection_id)
                        .limit(limit).offset(offset)).mappings().all()
    return [dict(r) for r in rows], total


def claim_run(conn: Connection, run_id: int, seen_status: str) -> bool:
    """Mark a run as running, unless its status changed since it was read: only one resume can win."""
    result = conn.execute(update(pipeline_runs).where(pipeline_runs.c.run_id == run_id, pipeline_runs.c.status == seen_status)
                          .values(status="running"))
    return result.rowcount == 1


def is_stale(run: dict, older_than: timedelta) -> bool:
    """True when a run has shown no progress for this long: neither its start nor its latest log entry is newer."""
    if run["started_at"] is None:
        return False
    seen = [as_utc(run["started_at"])] + [as_utc(datetime.fromisoformat(entry["at"])) for entry in (run["log"] or [])[-1:]]
    return max(seen) < now_utc() - older_than


def stale_runs(conn: Connection, older_than: timedelta) -> list[int]:
    """Runs marked running without progress for this long: their process probably stopped (a crash or a restart).

    They are only reported, so an admin can resume them; a slow run that is still working is never touched.
    """
    rows = conn.execute(select(pipeline_runs.c.run_id, pipeline_runs.c.started_at, pipeline_runs.c.log)
                        .where(pipeline_runs.c.status == "running")).mappings().all()
    return sorted(run["run_id"] for run in rows if is_stale(run, older_than))


def as_utc(moment: datetime) -> datetime:
    """SQLite gives back naive datetimes (stored in UTC); PostgreSQL gives aware ones."""
    return moment.replace(tzinfo=timezone.utc) if moment.tzinfo is None else moment


def summary(conn: Connection, recent: int = 10, stale_after: timedelta = timedelta(minutes=60)) -> dict:
    """Totals over every run, rejections by rule, the quality of the latest runs, and runs that look stuck."""
    by_status = dict(conn.execute(select(pipeline_runs.c.status, func.count())
                                  .group_by(pipeline_runs.c.status)).all())
    totals = conn.execute(select(*[func.coalesce(func.sum(pipeline_runs.c[c]), 0).label(c) for c in SUMMED])
                          ).mappings().one()
    rules = conn.execute(select(pipeline_rejections.c.kind, pipeline_rejections.c.rule, func.count().label("n"))
                         .group_by(pipeline_rejections.c.kind, pipeline_rejections.c.rule)
                         .order_by(func.count().desc(), pipeline_rejections.c.rule)).mappings().all()
    latest, _ = list_runs(conn, limit=recent)
    return {"runs": {s: by_status.get(s, 0) for s in RUN_STATUSES}, "totals": dict(totals),
            "rejections_by_rule": [dict(r) for r in rules], "recent_runs": latest,
            "stale_runs": stale_runs(conn, stale_after), "stale_after_minutes": int(stale_after.total_seconds() // 60)}


# ---------------------------------------------------------------- loading tickets

def estimate(value: float) -> float:
    """An estimate as the column stores it."""
    return NUM_TYPE(round(float(value), ESTIMATE_DECIMALS))


def current_tickets(conn: Connection, ids: list[str]) -> dict[str, dict]:
    """The loaded fields of the tickets that already exist, by ID."""
    found = {}
    for start in range(0, len(ids), CHUNK):
        rows = conn.execute(
            select(tickets.c.ticket_id, customers.c.name.label("customer"), tickets.c.estimate_hours,
                   tickets.c.opened_on, tickets.c.status)
            .select_from(tickets.join(customers, customers.c.customer_id == tickets.c.customer_id))
            .where(tickets.c.ticket_id.in_(ids[start:start + CHUNK]))).mappings().all()
        found.update({r["ticket_id"]: dict(r) for r in rows})
    return found


def current_statuses(conn: Connection, ids: list[str]) -> dict[str, str]:
    return {tid: row["status"] for tid, row in current_tickets(conn, ids).items()}


def resolve_customers(conn: Connection, names: set[str]) -> dict[str, str]:
    """Each incoming name mapped to the spelling already stored for the same customer (the Module 9 name rule:
    case, punctuation and company suffixes do not make a new customer)."""
    known = {normalise_name(n): n for n in conn.execute(select(customers.c.name)).scalars()}
    return {n: known.get(normalise_name(n), n) for n in names}


def expected_rows(conn: Connection, rows: list[dict]) -> list[dict]:
    """The accepted rows exactly as they will be stored: known customer spelling, column precision."""
    spelled = resolve_customers(conn, {r["customer"] for r in rows})
    return [{"ticket_id": r["ticket_id"], "customer": spelled[r["customer"]],
             "estimate_hours": estimate(r["estimate_hours"]), "opened_on": r["opened_on"],
             "status": r["status"]} for r in rows]


def differences(old: dict, new: dict) -> dict[str, tuple]:
    out = {}
    for name in LOADED_FIELDS:
        before, after = old[name], new[name]
        if name == "estimate_hours":
            before = estimate(before)
        if before != after:
            out[name] = (before, after)
    return out


def apply_rows(conn: Connection, rows: list[dict], run_id: int) -> dict:
    """Insert new tickets and update changed ones; leave identical ones alone. Every change goes in the history."""
    rows = expected_rows(conn, rows)
    before = current_tickets(conn, [r["ticket_id"] for r in rows])
    changes = []
    for row in rows:
        old = before.get(row["ticket_id"])
        diff = None if old is None else differences(old, row)
        if diff is None or diff:
            changes.append((row, diff))
    written = [row for row, _ in changes]
    ids = upsert_parties(conn, sorted({r["customer"] for r in written}))
    upsert_rows(conn, [{"ticket_id": r["ticket_id"], "customer_id": ids[r["customer"]],
                        "estimate_hours": r["estimate_hours"], "opened_on": r["opened_on"], "status": r["status"]}
                       for r in written])
    for row, diff in changes:
        if diff is None:
            activity_repo.record(conn, row["ticket_id"], None, "imported", new_value=f"run {run_id}")
            continue
        for name, (old_value, new_value) in diff.items():
            activity_repo.record(conn, row["ticket_id"], None, "status_changed" if name == "status" else "updated",
                                 field=name, old_value=old_value, new_value=new_value)
    inserted = sum(1 for _, diff in changes if diff is None)
    return {"inserted": inserted, "updated": len(changes) - inserted, "unchanged": len(rows) - len(changes)}


def reconcile(conn: Connection, rows: list[dict]) -> dict:
    """Source against target: every accepted row must now be in the database with exactly these values."""
    expected = expected_rows(conn, rows)
    stored = current_tickets(conn, [r["ticket_id"] for r in expected])
    mismatches, wrong = [], set()
    for row in expected:
        found = stored.get(row["ticket_id"])
        problems = (["missing"] if found is None else
                    [f"{name}: expected {new}, found {old}" for name, (old, new) in differences(found, row).items()])
        if problems:
            wrong.add(row["ticket_id"])
            mismatches += [f"{row['ticket_id']} {problem}" for problem in problems]
    return {"checked": len(expected), "matched": len(expected) - len(wrong), "mismatches": mismatches}


def as_date(value) -> date:
    return value if isinstance(value, date) else date.fromisoformat(str(value)[:10])
