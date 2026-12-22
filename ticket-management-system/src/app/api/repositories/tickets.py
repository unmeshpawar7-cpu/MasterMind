"""Tickets, read with their customer, category, reporter and assignee joined in."""
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import case, delete, func, insert, or_, select, union, update
from sqlalchemy.engine import Connection

from app.api.repositories.common import contains, page
from app.schema import PRIORITIES, STATUSES, categories, customers, ticket_activity, ticket_comments, tickets, users

OPEN_STATUSES = ("new", "in_progress", "pending")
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
    ids: list[str] | None = None                # only these tickets (what the history-based filters left)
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
    from app.api.ticket_facts import day_start   # local import: ticket_facts imports this module's tables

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
        where.append(tickets.c.created_at < day_start(f.created_to + timedelta(days=1)))
    if f.opened_from:
        where.append(tickets.c.opened_on >= f.opened_from)
    if f.opened_to:
        where.append(tickets.c.opened_on <= f.opened_to)
    if f.ids is not None:
        where.append(tickets.c.ticket_id.in_(f.ids))
    return where


def search(conn: Connection, f: TicketQuery) -> tuple[list[dict], int]:
    query = _select().where(*simple_conditions(f))
    key = SORTS[f.sort]
    query = query.order_by(key.desc() if f.order == "desc" else key.asc(), tickets.c.ticket_id)
    return page(conn, query, f.limit, f.offset)


def next_ticket_id(conn: Connection) -> str:
    """The next generated ID, T-1000 upwards, so it can never collide with a source or v1 ID.

    IDs of deleted tickets are never reused: the activity log still holds their history.
    """
    def generated(column):
        return select(column.label("ticket_id")).where(column.like("T-%"), func.length(column) >= 6)

    ids = conn.execute(union(generated(tickets.c.ticket_id), generated(ticket_activity.c.ticket_id))).scalars()
    numbers = [int(i[2:]) for i in ids if i[2:].isdigit()]
    return f"T-{max(numbers, default=FIRST_GENERATED_NUMBER - 1) + 1}"


def insert_ticket(conn: Connection, values: dict) -> None:
    conn.execute(insert(tickets).values(**values))


def update_ticket(conn: Connection, ticket_id: str, values: dict) -> None:
    conn.execute(update(tickets).where(tickets.c.ticket_id == ticket_id).values(**values))


def delete_ticket(conn: Connection, ticket_id: str) -> None:
    conn.execute(delete(tickets).where(tickets.c.ticket_id == ticket_id))


def count_by(conn: Connection, column_name: str, reporter_id: int | None = None, where: tuple = ()) -> dict[str, int]:
    """{value: number of tickets} for status or priority (GROUP BY, Module 6)."""
    column = tickets.c[column_name]
    query = select(column, func.count()).where(*where).group_by(column)
    if reporter_id is not None:
        query = query.where(tickets.c.reporter_id == reporter_id)
    return {value: n for value, n in conn.execute(query).all()}


def by_ids(conn: Connection, ids: list[str]) -> dict[str, dict]:
    """The tickets with these IDs (missing ones are left out), by ID."""
    if not ids:
        return {}
    return {r["ticket_id"]: dict(r) for r in conn.execute(_select().where(tickets.c.ticket_id.in_(ids))).mappings()}


def count_where(conn: Connection, *conditions) -> int:
    return conn.execute(select(func.count()).select_from(tickets).where(*conditions)).scalar_one()
