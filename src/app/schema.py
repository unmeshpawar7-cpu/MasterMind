# Module 7 | Days 3 and 4 | Ticket schema and indexes
# Module 8 | Day 4 | Worklog reconciliation
"""The database schema: tables, keys and rules.

Alembic compares this file with the database to write migrations (Day 4).
See the SQL it means:  uv run python -m app.schema   (or: ... -m app.schema postgresql)
"""
import sys

from sqlalchemy import CheckConstraint, Column, Date, ForeignKey, Index, Integer, MetaData, Numeric, String, Table, Text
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
    Column("ticket_id", String(20), primary_key=True),
    Column("customer_id", Integer, ForeignKey("customers.customer_id"), nullable=False),
    Column("estimate_hours", Numeric(6, 1, asdecimal=False), nullable=False),
    Column("opened_on", Date, nullable=False),
    Column("status", String(20), nullable=False),
    Column("notes", Text, nullable=True),  # new and optional: old code keeps working
    CheckConstraint("estimate_hours >= 0", name="estimate_hours_not_negative"),
    CheckConstraint("status IN ('new', 'in_progress', 'resolved')", name="status_allowed"),
)

# Speeds up "rows in a status, in opened_on order" (the dashboard's main question).
Index("ix_tickets_status_opened_on", tickets.c.status, tickets.c.opened_on)


# A second source, as it arrives from outside: no foreign key on purpose.
# References can be messy or wrong; the reconciliation finds out which.
worklogs = Table(
    "worklogs",
    metadata,
    Column("worklog_id", String(20), primary_key=True),
    Column("ticket_ref", String(30), nullable=False),
    Column("customer_name", String(100), nullable=False),
    Column("hours_logged", Numeric(6, 1, asdecimal=False), nullable=False),
    Column("logged_on", Date, nullable=False),
)

# Joins look up ticket_ref all the time.
Index("ix_worklogs_ticket_ref", worklogs.c.ticket_ref)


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
