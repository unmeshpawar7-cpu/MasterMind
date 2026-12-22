"""Service-level targets: how long a ticket of each priority may stay unresolved.

The clock starts when the ticket is created and runs while it is unresolved (new, in progress or pending).
An unresolved ticket is
    breached  once the whole target has passed,
    at risk   when less than 20% of the target is left,
    on track  otherwise.
Resolved and closed tickets have no SLA state.
"""
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.engine import Connection

from app.schema import PRIORITIES, sla_targets

DEFAULT_TARGET_HOURS = {"critical": 4.0, "high": 8.0, "medium": 24.0, "low": 72.0}
AT_RISK_SHARE = 0.2               # "at risk" = less than this share of the target left
STATES = ("breached", "at_risk", "on_track")
UNRESOLVED = ("new", "in_progress", "pending")


def state(status: str, priority: str, created_at: datetime, now: datetime, targets: dict[str, float]) -> str | None:
    """breached, at_risk or on_track for an unresolved ticket; None for a resolved or closed one."""
    if status not in UNRESOLVED:
        return None
    target = timedelta(hours=targets[priority])
    elapsed = now - created_at
    if elapsed >= target:
        return "breached"
    if elapsed > target * (1 - AT_RISK_SHARE):
        return "at_risk"
    return "on_track"


def deadline(priority: str, created_at: datetime, targets: dict[str, float]) -> datetime:
    return created_at + timedelta(hours=targets[priority])


def load_targets(conn: Connection) -> dict[str, float]:
    """The target hours per priority: the stored ones, with the defaults for any priority not stored."""
    stored = dict(conn.execute(select(sla_targets.c.priority, sla_targets.c.target_hours)).all())
    return {p: float(stored.get(p, DEFAULT_TARGET_HOURS[p])) for p in PRIORITIES}


def save_targets(conn: Connection, changes: dict[str, float]) -> dict[str, float]:
    """Store new target hours for some priorities; returns every target afterwards."""
    stored = set(conn.execute(select(sla_targets.c.priority)).scalars())
    for priority, hours in changes.items():
        if priority in stored:
            conn.execute(sla_targets.update().where(sla_targets.c.priority == priority).values(target_hours=hours))
        else:
            conn.execute(sla_targets.insert().values(priority=priority, target_hours=hours))
    return load_targets(conn)
