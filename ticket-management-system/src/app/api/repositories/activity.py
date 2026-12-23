"""The audit trail: who changed what on which ticket, and when."""
from sqlalchemy import insert, select
from sqlalchemy.engine import Connection

from app.api.repositories.common import page
from app.schema import ticket_activity, tickets, users

MAX_VALUE_LENGTH = 200


def _short(value) -> str | None:
    if value is None:
        return None
    text = str(value)
    return text if len(text) <= MAX_VALUE_LENGTH else text[:MAX_VALUE_LENGTH - 1] + "…"


def record(conn: Connection, ticket_id: str, actor_id: int | None, action: str,
           field: str | None = None, old_value=None, new_value=None) -> None:
    conn.execute(insert(ticket_activity).values(ticket_id=ticket_id, actor_id=actor_id, action=action, field=field,
                                                old_value=_short(old_value), new_value=_short(new_value)))


def _select():
    return (select(ticket_activity, users.c.username.label("actor_username"),
                   users.c.full_name.label("actor_full_name"))
            .select_from(ticket_activity.outerjoin(users, users.c.user_id == ticket_activity.c.actor_id))
            .order_by(ticket_activity.c.created_at.desc(), ticket_activity.c.activity_id.desc()))


def list_for_ticket(conn: Connection, ticket_id: str) -> list[dict]:
    query = _select().where(ticket_activity.c.ticket_id == ticket_id)
    return [dict(r) for r in conn.execute(query).mappings()]


def recent(conn: Connection, *, limit: int, offset: int = 0, reporter_id: int | None = None,
           ticket_id: str | None = None, actor_id: int | None = None,
           action: str | None = None, skip_actions: tuple = (), ticket_where: tuple = (), since=None, until=None) -> tuple[list[dict], int]:
    """The newest entries first. reporter_id limits it to activity on that person's own tickets, and
    ticket_where to activity on the tickets that match those conditions now."""
    query = _select()
    owned = ([tickets.c.reporter_id == reporter_id] if reporter_id is not None else []) + list(ticket_where)
    if owned:
        query = query.where(ticket_activity.c.ticket_id.in_(select(tickets.c.ticket_id).where(*owned)))
    if ticket_id:
        query = query.where(ticket_activity.c.ticket_id == ticket_id)
    if actor_id is not None:
        query = query.where(ticket_activity.c.actor_id == actor_id)
    if action:
        query = query.where(ticket_activity.c.action == action)
    if skip_actions:
        query = query.where(ticket_activity.c.action.not_in(skip_actions))
    if since is not None:           # only entries made in [since, until)
        query = query.where(ticket_activity.c.created_at >= since)
    if until is not None:
        query = query.where(ticket_activity.c.created_at < until)
    return page(conn, query, limit, offset)
