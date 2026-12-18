"""The tickets repository: the API's data, kept in the database (Module 7's schema).

It has the same five methods as Module 14's in-memory Store, so the endpoints don't change.
Only this file knows SQL; the API only knows "list, get, add, update".
"""
from sqlalchemy import func, insert, select, update
from sqlalchemy.engine import Connection, Engine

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
        found = conn.execute(select(PARTY_TABLE.c[PARTY_ID]).where(PARTY_TABLE.c.name == name)).scalar()
        if found is not None:
            return found
        return conn.execute(insert(PARTY_TABLE).values(name=name).returning(PARTY_TABLE.c[PARTY_ID])).scalar_one()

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
        # TODO 1: run self._select().where(TABLE.c[ID] == key) on a connection
        #   (with self.engine.connect() as conn), take .mappings().first(),
        #   and return dict(row) - or None when there is no row.
        with self.engine.connect() as conn:
            row = conn.execute(self._select().where(TABLE.c[ID] == key)).mappings().first()
        return dict(row) if row is not None else None

    def add(self, row: dict) -> dict:
        """Add one row in ONE transaction (the party too, if it is new); KeyError if the ID exists."""
        # TODO 2: if self.get(row[ID]) is not None: raise KeyError(row[ID]).
        #   Then, inside `with self.engine.begin() as conn:` (one transaction):
        #     party_id = self._party_id(conn, row[PARTY])
        #     conn.execute(insert(TABLE).values({ID: ..., PARTY_ID: party_id, NUM: ..., DATE: ..., "status": ...}))
        #   If the insert fails, the new party is rolled back too. Return self.get(row[ID]).
        if self.get(row[ID]) is not None:
            raise KeyError(row[ID])
        with self.engine.begin() as conn:
            party_id = self._party_id(conn, row[PARTY])
            conn.execute(insert(TABLE).values({ID: row[ID], PARTY_ID: party_id, NUM: row[NUM],
                                               DATE: row[DATE], "status": row["status"]}))
        return self.get(row[ID])

    def update(self, key: str, changes: dict) -> dict | None:
        """Change some fields of one row; None if the ID doesn't exist."""
        # TODO 3: inside `with self.engine.begin() as conn:` run
        #   update(TABLE).where(TABLE.c[ID] == key).values(**changes).
        #   If result.rowcount == 0, return None. Otherwise return self.get(key).
        with self.engine.begin() as conn:
            result = conn.execute(update(TABLE).where(TABLE.c[ID] == key).values(**changes))
        if result.rowcount == 0:
            return None
        return self.get(key)
