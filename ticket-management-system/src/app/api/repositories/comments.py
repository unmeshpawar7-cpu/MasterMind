"""The conversation on a ticket."""
from sqlalchemy import insert, select
from sqlalchemy.engine import Connection

from app.schema import ticket_comments, users


def _select():
    return (select(ticket_comments.c.comment_id, ticket_comments.c.ticket_id, ticket_comments.c.body,
                   ticket_comments.c.created_at, ticket_comments.c.author_id,
                   users.c.username.label("author_username"), users.c.full_name.label("author_full_name"))
            .select_from(ticket_comments.join(users, users.c.user_id == ticket_comments.c.author_id)))


def list_for_ticket(conn: Connection, ticket_id: str) -> list[dict]:
    query = (_select().where(ticket_comments.c.ticket_id == ticket_id)
             .order_by(ticket_comments.c.created_at, ticket_comments.c.comment_id))
    return [dict(r) for r in conn.execute(query).mappings()]


def add(conn: Connection, ticket_id: str, author_id: int, body: str) -> dict:
    comment_id = conn.execute(insert(ticket_comments).values(ticket_id=ticket_id, author_id=author_id, body=body)
                              .returning(ticket_comments.c.comment_id)).scalar_one()
    return dict(conn.execute(_select().where(ticket_comments.c.comment_id == comment_id)).mappings().one())
