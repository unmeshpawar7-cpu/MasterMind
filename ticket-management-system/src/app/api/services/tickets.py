"""Tickets: create, read, search, change, assign, comment, delete, with an activity entry for every change.

Each public method that writes opens ONE transaction, so a change and its activity entries are saved
together or not at all (Modules 12 and 15).
"""
import logging
from contextlib import nullcontext
from datetime import date, datetime, timezone

from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import IntegrityError, ProgrammingError

from app.api import permissions, sla, ticket_facts
from app.api.errors import AppError, forbidden, not_found
from app.api.repositories import activity as activity_repo
from app.api.repositories import categories as categories_repo
from app.api.repositories import comments as comments_repo
from app.api.repositories import tickets as tickets_repo
from app.api.repositories import users as users_repo
from app.api.repositories.customers import ensure_customer
from app.api.repositories.tickets import TicketQuery
from app.api.security import has_role

log = logging.getLogger(__name__)
CREATE_ATTEMPTS = 3
NO_PRIVILEGE = "42501"   # PostgreSQL: the database login may not do this (app.db_roles)
SPECIAL_ACTIONS = {"status": "status_changed", "priority": "priority_changed"}
TEXT_FIELDS = {"description", "notes"}   # logged as "changed", without copying the text


class TicketService:
    def __init__(self, engine: Engine, connection: Connection | None = None):
        self.connection = connection
        self.engine = engine

    def _transaction(self):
        # A confirmed assistant action shares a transaction with its audit receipt.
        return nullcontext(self.connection) if self.connection is not None else self.engine.begin()

    # ------------------------------------------------------------ reading

    def get(self, user: dict, ticket_id: str) -> dict:
        with self.engine.connect() as conn:
            return self._visible_ticket(conn, user, ticket_id)

    def search(self, user: dict, query: TicketQuery, history_filters: dict[str, str] | None = None
               ) -> tuple[list[dict], int]:
        """A page of tickets. history_filters (sla, backlog_on, ...: see app.api.ticket_facts) are decided from each
        ticket's history, the same way the dashboard counts them."""
        if not permissions.sees_everything(user):
            query.reporter_id = user["user_id"]   # a requester's list holds only their own tickets
        with self.engine.connect() as conn:
            if history_filters:
                ctx = ticket_facts.Context(user["user_id"], has_role(user, "clerk"), datetime.now(timezone.utc),
                                           sla.load_targets(conn))
                facts = ticket_facts.fetch(conn, tickets_repo.simple_conditions(query))
                kept = {f.ticket_id for f in ticket_facts.matching(facts, history_filters, ctx)}
                return tickets_repo.search_among(conn, query, kept)
            return tickets_repo.search(conn, query)

    def comments(self, user: dict, ticket_id: str) -> list[dict]:
        with self.engine.connect() as conn:
            self._visible_ticket(conn, user, ticket_id)
            return comments_repo.list_for_ticket(conn, ticket_id)

    def activity(self, user: dict, ticket_id: str) -> list[dict]:
        with self.engine.connect() as conn:
            self._visible_ticket(conn, user, ticket_id)
            return activity_repo.list_for_ticket(conn, ticket_id)

    # ------------------------------------------------------------ writing

    def create(self, user: dict, data: dict) -> dict:
        """A new ticket reported by the caller. Only agents may set the agent-only fields."""
        restricted = sorted(set(data) & permissions.CREATE_AGENT_ONLY)
        if restricted and not has_role(user, "clerk"):
            raise forbidden(f"Only support agents can set {', '.join(restricted)} on a new ticket")
        for attempt in range(1, CREATE_ATTEMPTS + 1):
            try:
                with self._transaction() as conn:
                    return self._insert(conn, user, data)
            except IntegrityError:
                if self.connection is not None:
                    raise
                # The IDs are locked, but a new customer's name can still be added twice at the same moment.
                log.warning("ticket creation collided on attempt %s; retrying", attempt)
        raise AppError(409, "Could not create the ticket; please try again")

    def _insert(self, conn: Connection, user: dict, data: dict) -> dict:
        if data.get("category_id") is not None:
            self._active_category(conn, data["category_id"])
        if data.get("assignee_id") is not None:
            self._assignable_user(conn, data["assignee_id"])
        tickets_repo.lock_numbering(conn)
        ticket_id = tickets_repo.next_ticket_id(conn)
        customer = data.get("customer") or user.get("full_name") or user["username"]
        tickets_repo.insert_ticket(conn, {
            "ticket_id": ticket_id,
            "customer_id": ensure_customer(conn, customer),
            "estimate_hours": data.get("estimate_hours") or 0.0,
            "opened_on": data.get("opened_on") or date.today(),
            "status": data.get("status") or "new",
            "title": data["title"],
            "description": data.get("description"),
            "priority": data.get("priority") or "medium",
            "category_id": data.get("category_id"),
            "reporter_id": user["user_id"],
            "assignee_id": data.get("assignee_id"),
        })
        activity_repo.record(conn, ticket_id, user["user_id"], "created", new_value=data["title"])
        if data.get("assignee_id") is not None:
            assigned = users_repo.get_by_id(conn, data["assignee_id"])
            activity_repo.record(conn, ticket_id, user["user_id"], "assigned", "assignee_id",
                                 None, assigned["username"])
        return tickets_repo.get(conn, ticket_id)

    def update(self, user: dict, ticket_id: str, changes: dict) -> dict:
        """Change some fields. Every field that really changes gets one activity entry."""
        if not changes:
            raise AppError(400, "Send at least one field to change")
        with self._transaction() as conn:
            ticket = self._visible_ticket(conn, user, ticket_id)
            allowed = permissions.editable_fields(user, ticket)
            refused = sorted(set(changes) - allowed)
            if refused:
                if not allowed:
                    raise forbidden("You cannot change this ticket")
                raise forbidden(f"You cannot change {', '.join(refused)} on this ticket")
            values, entries = self._changes(conn, ticket, changes)
            if values:
                tickets_repo.update_ticket(conn, ticket_id, values)
                for field, action, old, new in entries:
                    activity_repo.record(conn, ticket_id, user["user_id"], action, field, old, new)
            return tickets_repo.get(conn, ticket_id)

    def _changes(self, conn: Connection, ticket: dict, changes: dict) -> tuple[dict, list[tuple]]:
        """The column values to write and the activity entries to record, for fields that differ."""
        values, entries = {}, []
        for field, new in changes.items():
            if field == "customer":
                if new != ticket["customer"]:
                    values["customer_id"] = ensure_customer(conn, new)
                    entries.append((field, "updated", ticket["customer"], new))
                continue
            old = ticket[field]
            if new == old:
                continue
            values[field] = new
            if field == "assignee_id":
                new_name = self._assignable_user(conn, new)["username"] if new is not None else None
                action = "assigned" if new is not None else "unassigned"
                entries.append((field, action, ticket["assignee_username"], new_name))
            elif field == "category_id":
                new_name = self._active_category(conn, new)["name"] if new is not None else None
                entries.append((field, "updated", ticket["category_name"], new_name))
            elif field in TEXT_FIELDS:
                entries.append((field, "updated", None, None))
            else:
                entries.append((field, SPECIAL_ACTIONS.get(field, "updated"), old, new))
        return values, entries

    def add_comment(self, user: dict, ticket_id: str, body: str) -> dict:
        with self._transaction() as conn:
            ticket = self._visible_ticket(conn, user, ticket_id)
            if not permissions.can_comment(user, ticket):
                raise forbidden("You cannot comment on this ticket")
            comment = comments_repo.add(conn, ticket_id, user["user_id"], body)
            activity_repo.record(conn, ticket_id, user["user_id"], "commented")   # the text stays with the comment
            return comment

    def delete(self, user: dict, ticket_id: str) -> None:
        """Admins only (checked by the endpoint). Comments go with the ticket; the activity log stays."""
        try:
            with self._transaction() as conn:
                ticket = tickets_repo.get(conn, ticket_id)
                if ticket is None:
                    raise not_found(ticket_id)
                tickets_repo.delete_ticket(conn, ticket_id)
                activity_repo.record(conn, ticket_id, user["user_id"], "deleted", old_value=ticket["title"])
        except ProgrammingError as err:
            if getattr(err.orig, "sqlstate", None) != NO_PRIVILEGE:
                raise
            raise forbidden("Deleting tickets is turned off on this server; close the ticket instead") from None

    # ------------------------------------------------------------ checks

    @staticmethod
    def _visible_ticket(conn: Connection, user: dict, ticket_id: str) -> dict:
        """The ticket, or 404 when it does not exist or the caller may not see it (no hint either way)."""
        ticket = tickets_repo.get(conn, ticket_id)
        if ticket is None or not permissions.can_view(user, ticket):
            raise not_found(ticket_id)
        return ticket

    @staticmethod
    def _active_category(conn: Connection, category_id: int) -> dict:
        category = categories_repo.get(conn, category_id)
        if category is None or not category["is_active"]:
            raise AppError(400, f"Category {category_id} does not exist or is not active")
        return category

    @staticmethod
    def _assignable_user(conn: Connection, user_id: int) -> dict:
        account = users_repo.get_by_id(conn, user_id)
        if account is None or not account["is_active"] or account["role"] not in users_repo.AGENT_ROLES:
            raise AppError(400, f"User {user_id} is not an active support agent or admin")
        return account
