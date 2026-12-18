"""Customers: each name is stored once and tickets point at it (Module 7)."""
from sqlalchemy import insert, select
from sqlalchemy.engine import Connection

from app.schema import customers


def ensure_customer(conn: Connection, name: str) -> int:
    """The customer's ID, adding the customer first if the name is new (inside the caller's transaction)."""
    found = conn.execute(select(customers.c.customer_id).where(customers.c.name == name)).scalar()
    if found is not None:
        return found
    return conn.execute(insert(customers).values(name=name).returning(customers.c.customer_id)).scalar_one()
