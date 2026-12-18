"""Small query helpers shared by the repositories."""
from sqlalchemy import ColumnElement, Select, func, select
from sqlalchemy.engine import Connection


def like_pattern(text: str) -> str:
    """'%text%' for a case-insensitive LIKE, with the user's own % and _ taken literally."""
    escaped = text.lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def contains(column: ColumnElement, text: str) -> ColumnElement[bool]:
    return func.lower(column).like(like_pattern(text), escape="\\")


def page(conn: Connection, query: Select, limit: int, offset: int) -> tuple[list[dict], int]:
    """One page of rows and the total number of rows the query matches (paging in SQL)."""
    total = conn.execute(select(func.count()).select_from(query.order_by(None).subquery())).scalar_one()
    rows = [dict(r) for r in conn.execute(query.limit(limit).offset(offset)).mappings()]
    return rows, total
