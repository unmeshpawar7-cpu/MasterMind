"""The database schema: tables, keys and rules.

Alembic compares this file with the database to write migrations (Day 4).
See the SQL it means:  uv run python -m app.schema   (or: ... -m app.schema postgresql)
"""
import sys

from sqlalchemy import CheckConstraint, Column, Date, ForeignKey, Integer, MetaData, Numeric, String, Table
from sqlalchemy.schema import CreateIndex, CreateTable

# Fixed names for keys and rules, so every database and every migration agrees.
NAMING = {
    "pk": "pk_%(table_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "ix": "ix_%(column_0_label)s",
}
metadata = MetaData(naming_convention=NAMING)

# One row per customer: the name is stored once, every ticket points at it.
customers = Table(
    "customers",
    metadata,
    Column("customer_id", Integer, primary_key=True),
    Column("name", String(100), nullable=False, unique=True),
)

tickets = Table(
    "tickets",
    metadata,
    # TODO 2: ticket_id is the primary key (a text ID like "T-900")
    Column("ticket_id", String(20)),
    # TODO 3: customer_id must point at customers.customer_id (a foreign key) and can never be empty
    Column("customer_id", Integer),
    # TODO 4: estimate_hours and opened_on can never be empty
    Column("estimate_hours", Numeric(6, 1, asdecimal=False)),
    Column("opened_on", Date),
    Column("status", String(20), nullable=False),
    # TODO 5: two CHECK rules, named estimate_hours_not_negative and status_allowed:
    #         estimate_hours >= 0, and status IN ('new', 'in_progress', 'resolved')
)


def show_sql(dialect_name: str = "sqlite") -> str:
    """The CREATE TABLE statements this schema means, for one database dialect."""
    if dialect_name == "postgresql":
        from sqlalchemy.dialects import postgresql as dialect_module
    else:
        from sqlalchemy.dialects import sqlite as dialect_module
    dialect = dialect_module.dialect()
    parts = [str(CreateTable(t).compile(dialect=dialect)).strip() + ";" for t in metadata.sorted_tables]
    for t in metadata.sorted_tables:
        parts += [str(CreateIndex(i).compile(dialect=dialect)).strip() + ";" for i in t.indexes]
    return "\n\n".join(parts)


if __name__ == "__main__":
    print(show_sql(sys.argv[1] if len(sys.argv) > 1 else "sqlite"))
