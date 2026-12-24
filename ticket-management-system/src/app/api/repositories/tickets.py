"""Tickets, read with their customer, category, reporter and assignee joined in."""
from dataclasses import dataclass
from datetime import date

from sqlalchemy import case, delete, false, func, insert, or_, select, text, update
from sqlalchemy.engine import Connection

from app.api.repositories.common import contains, page
from app.schema import PRIORITIES, STATUSES, categories, customers, ticket_activity, ticket_comments, tickets, users

OPEN_STATUSES = ("new", "in_progress", "pending")
NUMBER_LOCK_KEY = 7_204_318_116   # any constant that nothing else locks (the pipeline's load uses ...115)
FIRST_GENERATED_NUMBER = 1000  # source and v1 IDs are T-000 to T-999 (contract pattern ^T-\d{3}$)

reporter = users.alias("reporter")
assignee = users.alias("assignee")

PRIORITY_RANK = case({p: i for i, p in enumerate(PRIORITIES)}, value=tickets.c.priority)
STATUS_RANK = case({s: i for i, s in enumerate(STATUSES)}, value=tickets.c.status)
SORTS = {
    "ticket_id": tickets.c.ticket_id,
    "opened_on": tickets.c.opened_on,
    "created_at": tickets.c.created_at,
    "updated_at": tickets.c.updated_at,
    "priority": PRIORITY_RANK,
    "status": STATUS_RANK,
    "title": tickets.c.title,
}


@dataclass
class TicketQuery:
    """Search, filters, sorting and paging for a ticket list."""
    q: str | None = None
    status: str | None = None
    priority: str | None = None
    category_id: int | None = None
    assignee_id: int | None = None
    unassigned: bool = False
    reporter_id: int | None = None
    open_only: bool = False
    customer_id: int | None = None
    category_none: bool = False                 # category_id=none: tickets without a category
    created_from: date | None = None            # local dates, inclusive (see app.api.ticket_facts)
    created_to: date | None = None
    opened_from: date | None = None
    opened_to: date | None = None
    sort: str = "updated_at"
    order: str = "desc"
    limit: int = 20
    offset: int = 0


def _select():
    comment_count = (select(func.count()).where(ticket_comments.c.ticket_id == tickets.c.ticket_id)
                     .correlate(tickets).scalar_subquery())
    return (select(tickets.c.ticket_id, tickets.c.title, tickets.c.description,
                   customers.c.name.label("customer"), tickets.c.estimate_hours, tickets.c.opened_on,
                   tickets.c.status, tickets.c.priority, tickets.c.notes,
                   tickets.c.category_id, categories.c.name.label("category_name"),
                   tickets.c.reporter_id, reporter.c.username.label("reporter_username"),
                   reporter.c.full_name.label("reporter_full_name"),
                   tickets.c.assignee_id, assignee.c.username.label("assignee_username"),
                   assignee.c.full_name.label("assignee_full_name"),
                   tickets.c.created_at, tickets.c.updated_at, comment_count.label("comment_count"))
            .select_from(tickets
                         .join(customers, customers.c.customer_id == tickets.c.customer_id)
                         .outerjoin(categories, categories.c.category_id == tickets.c.category_id)
                         .outerjoin(reporter, reporter.c.user_id == tickets.c.reporter_id)
                         .outerjoin(assignee, assignee.c.user_id == tickets.c.assignee_id)))


def get(conn: Connection, ticket_id: str) -> dict | None:
    row = conn.execute(_select().where(tickets.c.ticket_id == ticket_id)).mappings().first()
    return dict(row) if row else None


def simple_conditions(f: TicketQuery) -> list:
    """The list filters SQL can decide on its own (the rest need the ticket's history: app.api.ticket_facts)."""
    from app.api.ticket_facts import day_end, day_start   # local import: ticket_facts imports this module's tables

    where = []
    if f.q:
        where.append(or_(contains(tickets.c.ticket_id, f.q), contains(tickets.c.title, f.q),
                         contains(tickets.c.description, f.q), contains(customers.c.name, f.q)))
    if f.status:     # one status, or several separated by commas
        where.append(tickets.c.status.in_(f.status.split(",")))
    if f.open_only:
        where.append(tickets.c.status.in_(OPEN_STATUSES))
    if f.priority:   # one priority, or several separated by commas ("high,critical")
        where.append(tickets.c.priority.in_(f.priority.split(",")))
    if f.category_none:
        where.append(tickets.c.category_id.is_(None))
    elif f.category_id is not None:
        where.append(tickets.c.category_id == f.category_id)
    if f.unassigned:
        where.append(tickets.c.assignee_id.is_(None))
    elif f.assignee_id is not None:
        where.append(tickets.c.assignee_id == f.assignee_id)
    if f.reporter_id is not None:
        where.append(tickets.c.reporter_id == f.reporter_id)
    if f.customer_id is not None:
        where.append(tickets.c.customer_id == f.customer_id)
    if f.created_from:
        where.append(tickets.c.created_at >= day_start(f.created_from))
    if f.created_to:
        where.append(tickets.c.created_at < day_end(f.created_to))
    if f.opened_from:
        where.append(tickets.c.opened_on >= f.opened_from)
    if f.opened_to:
        where.append(tickets.c.opened_on <= f.opened_to)
    return where


def search(conn: Connection, f: TicketQuery) -> tuple[list[dict], int]:
    return page(conn, _select().where(*simple_conditions(f)).order_by(*_order(f)), f.limit, f.offset)


def _order(f: TicketQuery) -> tuple:
    key = SORTS[f.sort]
    return key.desc() if f.order == "desc" else key.asc(), tickets.c.ticket_id


def search_among(conn: Connection, f: TicketQuery, keep: set[str]) -> tuple[list[dict], int]:
    """The same page, but only of the tickets in keep (what the history-based filters left).

    The IDs are compared here: a database accepts only so many parameters in one IN (...) list."""
    query = (select(tickets.c.ticket_id)
             .select_from(tickets.join(customers, customers.c.customer_id == tickets.c.customer_id))
             .where(*simple_conditions(f)).order_by(*_order(f)))
    ids = [i for i in conn.execute(query).scalars() if i in keep]
    shown = ids[f.offset:f.offset + f.limit]
    rows = by_ids(conn, shown)
    return [rows[i] for i in shown if i in rows], len(ids)


def lock_numbering(conn: Connection) -> None:
    """Let one transaction at a time take the next ID; the others wait until it is saved.

    PostgreSQL: an advisory lock until the transaction ends. SQLite: any write, even of no rows, takes the
    database's write lock."""
    if conn.dialect.name == "postgresql":
        conn.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": NUMBER_LOCK_KEY})
    else:
        conn.execute(update(tickets).where(false()).values(status=tickets.c.status))


def next_ticket_id(conn: Connection) -> str:
    """The next generated ID, T-1000 upwards, so it can never collide with a source or v1 ID.

    IDs of deleted tickets are never reused: the activity log still holds their history.
    """
    def highest(column):       # equal lengths compare as numbers do
        return (select(column).where(func.length(column) >= 6, column.regexp_match(r"^T-[0-9]+$"))
                .order_by(func.length(column).desc(), column.desc()).limit(1))

    found = [conn.execute(highest(c)).scalar() for c in (tickets.c.ticket_id, ticket_activity.c.ticket_id)]
    numbers = [int(i[2:]) for i in found if i]
    return f"T-{max(numbers, default=FIRST_GENERATED_NUMBER - 1) + 1}"


def insert_ticket(conn: Connection, values: dict) -> None:
    conn.execute(insert(tickets).values(**values))


def update_ticket(conn: Connection, ticket_id: str, values: dict) -> None:
    conn.execute(update(tickets).where(tickets.c.ticket_id == ticket_id).values(**values))


def delete_ticket(conn: Connection, ticket_id: str) -> None:
    conn.execute(delete(tickets).where(tickets.c.ticket_id == ticket_id))


def by_ids(conn: Connection, ids: list[str]) -> dict[str, dict]:
    """The tickets with these IDs (missing ones are left out), by ID."""
    if not ids:
        return {}
    return {r["ticket_id"]: dict(r) for r in conn.execute(_select().where(tickets.c.ticket_id.in_(ids))).mappings()}
