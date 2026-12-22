"""Who may see and change a ticket (OWASP A01: deny by default, decide on the server).

Roles form a ladder (security.ROLES): user < viewer < clerk < admin.
- Anyone signed in can raise a ticket. A user sees, edits and comments on the tickets they reported.
- A viewer also reads every ticket.
- A clerk (support agent) changes any ticket: status, assignee, customer, estimate and the rest.
- An admin also deletes tickets and manages users and categories.
"""
from app.api.security import has_role

REPORTER_FIELDS = frozenset({"title", "description", "category_id", "priority"})
AGENT_FIELDS = REPORTER_FIELDS | {"status", "assignee_id", "customer", "estimate_hours", "opened_on", "notes"}
CREATE_AGENT_ONLY = frozenset({"status", "assignee_id", "customer", "estimate_hours", "opened_on"})


def is_reporter(user: dict, ticket: dict) -> bool:
    return ticket.get("reporter_id") is not None and ticket["reporter_id"] == user.get("user_id")


def can_view(user: dict, ticket: dict) -> bool:
    return has_role(user, "viewer") or is_reporter(user, ticket)


def can_comment(user: dict, ticket: dict) -> bool:
    return has_role(user, "clerk") or is_reporter(user, ticket)


def editable_fields(user: dict, ticket: dict) -> frozenset[str]:
    """The fields this user may change on this ticket (empty: none)."""
    if has_role(user, "clerk"):
        return AGENT_FIELDS
    if is_reporter(user, ticket) and ticket["status"] != "closed":
        return REPORTER_FIELDS
    return frozenset()


def sees_everything(user: dict) -> bool:
    return has_role(user, "viewer")
