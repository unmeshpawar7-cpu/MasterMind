"""Ticket categories."""
from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.engine import Connection

from app.schema import categories, tickets


def _with_counts():
    used = (select(tickets.c.category_id, func.count().label("ticket_count"))
            .group_by(tickets.c.category_id).subquery())
    return (select(categories, func.coalesce(used.c.ticket_count, 0).label("ticket_count"))
            .select_from(categories.outerjoin(used, used.c.category_id == categories.c.category_id)))


def list_all(conn: Connection, include_inactive: bool) -> list[dict]:
    query = _with_counts().order_by(categories.c.name)
    if not include_inactive:
        query = query.where(categories.c.is_active.is_(True))
    return [dict(r) for r in conn.execute(query).mappings()]


def get(conn: Connection, category_id: int) -> dict | None:
    row = conn.execute(_with_counts().where(categories.c.category_id == category_id)).mappings().first()
    return dict(row) if row else None


def name_in_use(conn: Connection, name: str, except_id: int | None = None) -> bool:
    query = select(categories.c.category_id).where(func.lower(categories.c.name) == name.lower())
    if except_id is not None:
        query = query.where(categories.c.category_id != except_id)
    return conn.execute(query).first() is not None


def create(conn: Connection, name: str, description: str | None) -> int:
    return conn.execute(insert(categories).values(name=name, description=description)
                        .returning(categories.c.category_id)).scalar_one()


def update_fields(conn: Connection, category_id: int, values: dict) -> None:
    conn.execute(update(categories).where(categories.c.category_id == category_id).values(**values))


def remove(conn: Connection, category_id: int) -> None:
    conn.execute(delete(categories).where(categories.c.category_id == category_id))


def tickets_by_category(conn: Connection) -> list[dict]:
    query = (select(func.coalesce(categories.c.name, "Uncategorised").label("category"),
                    func.count().label("n"))
             .select_from(tickets.outerjoin(categories, categories.c.category_id == tickets.c.category_id))
             .group_by(categories.c.name)
             .order_by(func.count().desc()))
    return [dict(r) for r in conn.execute(query).mappings()]
