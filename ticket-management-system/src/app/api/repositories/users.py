"""Accounts in the users table."""
from sqlalchemy import func, insert, or_, select, update
from sqlalchemy.engine import Connection

from app.api.repositories.common import contains, page
from app.schema import tickets, users

AGENT_ROLES = ("clerk", "admin")


def get_by_username(conn: Connection, username: str) -> dict | None:
    row = conn.execute(select(users).where(users.c.username == username)).mappings().first()
    return dict(row) if row else None


def get_by_id(conn: Connection, user_id: int) -> dict | None:
    row = conn.execute(select(users).where(users.c.user_id == user_id)).mappings().first()
    return dict(row) if row else None


def email_in_use(conn: Connection, email: str, except_user_id: int | None = None) -> bool:
    query = select(users.c.user_id).where(func.lower(users.c.email) == email.lower())
    if except_user_id is not None:
        query = query.where(users.c.user_id != except_user_id)
    return conn.execute(query).first() is not None


def create(conn: Connection, *, username: str, full_name: str, role: str, password_hash: str,
           email: str | None = None) -> dict:
    user_id = conn.execute(
        insert(users).values(username=username, email=email, full_name=full_name, role=role,
                             password_hash=password_hash).returning(users.c.user_id)).scalar_one()
    return get_by_id(conn, user_id)


def update_fields(conn: Connection, user_id: int, values: dict) -> None:
    conn.execute(update(users).where(users.c.user_id == user_id).values(**values))


def search(conn: Connection, *, q: str | None, role: str | None, is_active: bool | None,
           limit: int, offset: int) -> tuple[list[dict], int]:
    query = select(users).order_by(users.c.username)
    if q:
        query = query.where(or_(contains(users.c.username, q), contains(users.c.full_name, q),
                                contains(users.c.email, q)))
    if role:
        query = query.where(users.c.role == role)
    if is_active is not None:
        query = query.where(users.c.is_active == is_active)
    return page(conn, query, limit, offset)


def assignable(conn: Connection) -> list[dict]:
    """Active support agents and admins: the people a ticket can be assigned to."""
    query = (select(users.c.user_id, users.c.username, users.c.full_name, users.c.role)
             .where(users.c.role.in_(AGENT_ROLES), users.c.is_active.is_(True))
             .order_by(users.c.full_name))
    return [dict(r) for r in conn.execute(query).mappings()]


def count_by_role(conn: Connection) -> list[dict]:
    query = (select(users.c.role, users.c.is_active, func.count().label("n"))
             .group_by(users.c.role, users.c.is_active))
    return [dict(r) for r in conn.execute(query).mappings()]


def workload(conn: Connection, open_statuses: tuple[str, ...]) -> list[dict]:
    """Open tickets per agent, including agents with none (LEFT JOIN, Module 8)."""
    open_count = func.count(tickets.c.ticket_id)
    query = (select(users.c.user_id, users.c.username, users.c.full_name, open_count.label("open_assigned"))
             .select_from(users.outerjoin(
                 tickets, (tickets.c.assignee_id == users.c.user_id) & tickets.c.status.in_(open_statuses)))
             .where(users.c.role.in_(AGENT_ROLES), users.c.is_active.is_(True))
             .group_by(users.c.user_id, users.c.username, users.c.full_name)
             .order_by(open_count.desc(), users.c.username))
    return [dict(r) for r in conn.execute(query).mappings()]
