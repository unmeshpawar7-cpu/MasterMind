"""The tickets repository: the API's data, kept in the database (Module 7's schema).

It has the same five methods as Module 14's in-memory Store, so the endpoints don't change.
Only this file knows SQL; the API only knows "list, get, add, update".
"""
from sqlalchemy import func, insert, select, update
from sqlalchemy.engine import Connection, Engine

from app.api.repositories.customers import ensure_customer
from app.database import get_engine
from app.schema import customers as PARTY_TABLE
from app.schema import tickets as TABLE

ID, PARTY, NUM, DATE = "ticket_id", "customer", "estimate_hours", "opened_on"
PARTY_ID = "customer_id"


class SqlRepository:
    def __init__(self, engine: Engine | None = None):
        self.engine = engine or get_engine()

    def _select(self):
        """Rows as the API shows them: the party's name instead of its number."""
        return (select(TABLE.c[ID], PARTY_TABLE.c.name.label(PARTY), TABLE.c[NUM], TABLE.c[DATE], TABLE.c.status)
                .join(PARTY_TABLE, PARTY_TABLE.c[PARTY_ID] == TABLE.c[PARTY_ID]))

    def _party_id(self, conn: Connection, name: str) -> int:
        """The party's ID, adding the party first if it is new (inside the caller's transaction)."""
        return ensure_customer(conn, name)

    def count(self) -> int:
        with self.engine.connect() as conn:
            return conn.execute(select(func.count()).select_from(TABLE)).scalar_one()

    def list(self, status: str | None = None) -> list[dict]:
        """Every row (or one status), sorted by ID."""
        query = self._select().order_by(TABLE.c[ID])
        if status is not None:
            query = query.where(TABLE.c.status == status)
        with self.engine.connect() as conn:
            return [dict(r) for r in conn.execute(query).mappings()]

    def get(self, key: str) -> dict | None:
        """One row by ID, or None."""
        with self.engine.connect() as conn:
            row = conn.execute(self._select().where(TABLE.c[ID] == key)).mappings().first()
        return dict(row) if row is not None else None

    def add(self, row: dict) -> dict:
        """Add one row in ONE transaction (the party too, if it is new); KeyError if the ID exists."""
        if self.get(row[ID]) is not None:
            raise KeyError(row[ID])
        with self.engine.begin() as conn:
            party_id = self._party_id(conn, row[PARTY])
            conn.execute(insert(TABLE).values({ID: row[ID], PARTY_ID: party_id, NUM: row[NUM],
                                               DATE: row[DATE], "status": row["status"]}))
        return self.get(row[ID])

    def update(self, key: str, changes: dict) -> dict | None:
        """Change some fields of one row; None if the ID doesn't exist."""
        with self.engine.begin() as conn:
            result = conn.execute(update(TABLE).where(TABLE.c[ID] == key).values(**changes))
        if result.rowcount == 0:
            return None
        return self.get(key)
