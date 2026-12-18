"""The database schema: tables, keys and rules.

Modules 7 and 8 built customers, tickets and worklogs. The ticket management tables (users, categories,
ticket_comments, ticket_activity) and the extra ticket columns were added the backward-compatible way:
every new ticket column is optional or has a server default, so the course loader, pipeline and v1 API
keep working unchanged.

Alembic compares this file with the database to write migrations (Day 4).
See the SQL it means:  uv run python -m app.schema   (or: ... -m app.schema postgresql)
"""
import sys

from sqlalchemy import (Boolean, CheckConstraint, Column, Date, DateTime, ForeignKey, Index, Integer, MetaData,
                        Numeric, String, Table, Text, func, true)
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

# The allowed values, in workflow order. The data contract (Module 10) and API v1 accept only the
# first, second and fourth; "pending" and "closed" belong to ticket management (v2).
STATUSES = ("new", "in_progress", "pending", "resolved", "closed")
PRIORITIES = ("low", "medium", "high", "critical")
ROLE_NAMES = ("user", "viewer", "clerk", "admin")


def _in(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{v}'" for v in values)


# Accounts. Users are deactivated, never deleted, so tickets and comments keep their author.
users = Table(
    "users",
    metadata,
    Column("user_id", Integer, primary_key=True),
    Column("username", String(30), nullable=False, unique=True),
    Column("email", String(254), nullable=True, unique=True),
    Column("full_name", String(100), nullable=False),
    Column("role", String(20), nullable=False, server_default="user"),
    Column("password_hash", String(200), nullable=False),
    Column("is_active", Boolean, nullable=False, server_default=true()),
    Column("tokens_valid_after", DateTime(timezone=True), nullable=True),  # logout: older tokens are refused
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()),
    CheckConstraint(f"role IN ({_in(ROLE_NAMES)})", name="role_allowed"),
)

categories = Table(
    "categories",
    metadata,
    Column("category_id", Integer, primary_key=True),
    Column("name", String(50), nullable=False, unique=True),
    Column("description", String(200), nullable=True),
    Column("is_active", Boolean, nullable=False, server_default=true()),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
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
    # Ticket management: optional, or filled by the database, so course inserts stay valid.
    Column("title", String(200), nullable=True),
    Column("description", Text, nullable=True),
    Column("priority", String(20), nullable=False, server_default="medium"),
    Column("category_id", Integer, ForeignKey("categories.category_id"), nullable=True),
    Column("reporter_id", Integer, ForeignKey("users.user_id"), nullable=True),
    Column("assignee_id", Integer, ForeignKey("users.user_id"), nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("updated_at", DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()),
    CheckConstraint("estimate_hours >= 0", name="estimate_hours_not_negative"),
    CheckConstraint(f"status IN ({_in(STATUSES)})", name="status_allowed"),
    CheckConstraint(f"priority IN ({_in(PRIORITIES)})", name="priority_allowed"),
)

# Speeds up "rows in a status, in opened_on order" (the dashboard's main question).
Index("ix_tickets_status_opened_on", tickets.c.status, tickets.c.opened_on)
# Ticket lists filter by assignee, reporter, priority and category.
Index("ix_tickets_assignee_id", tickets.c.assignee_id)
Index("ix_tickets_reporter_id", tickets.c.reporter_id)
Index("ix_tickets_priority", tickets.c.priority)
Index("ix_tickets_category_id", tickets.c.category_id)

# The conversation on a ticket. Comments go with their ticket when it is deleted.
ticket_comments = Table(
    "ticket_comments",
    metadata,
    Column("comment_id", Integer, primary_key=True),
    Column("ticket_id", String(20), ForeignKey("tickets.ticket_id", ondelete="CASCADE"), nullable=False),
    Column("author_id", Integer, ForeignKey("users.user_id"), nullable=False),
    Column("body", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint("length(body) > 0", name="body_not_empty"),
)
Index("ix_ticket_comments_ticket_id_created_at", ticket_comments.c.ticket_id, ticket_comments.c.created_at)

# The audit trail. ticket_id has no foreign key on purpose: the history of a deleted ticket stays.
ticket_activity = Table(
    "ticket_activity",
    metadata,
    Column("activity_id", Integer, primary_key=True),
    Column("ticket_id", String(20), nullable=False),
    Column("actor_id", Integer, ForeignKey("users.user_id"), nullable=True),
    Column("action", String(30), nullable=False),
    Column("field", String(30), nullable=True),
    Column("old_value", Text, nullable=True),
    Column("new_value", Text, nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)
Index("ix_ticket_activity_ticket_id", ticket_activity.c.ticket_id)
Index("ix_ticket_activity_created_at", ticket_activity.c.created_at)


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
