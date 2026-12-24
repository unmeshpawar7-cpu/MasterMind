"""Tickets, their comments and their history."""
from datetime import date
from typing import Literal

from fastapi import APIRouter, Query, Response

from app.api.deps import Admin, SignedIn, Tickets
from app.api.errors import responses
from app.api.limits import ID_DIGITS, MAX_ID, RecordId
from app.api.security import has_role
from app.api.repositories.tickets import SORTS
from app.api.ticket_facts import to_ticket_query
from app.api.v2.schemas import (ActivityOut, AssignIn, CommentIn, CommentOut, TicketCreate,
                                TicketDetail, TicketPage, TicketPatch, next_offset)

router = APIRouter(prefix="/tickets", tags=["v2: tickets"])
PATH = "/api/v2/tickets"
SortField = Literal[tuple(SORTS)]
_PRIORITY = "(low|medium|high|critical)"
PRIORITY_LIST = rf"^{_PRIORITY}(,{_PRIORITY})*$"
_STATUS = "(new|in_progress|pending|resolved|closed)"
STATUS_LIST = rf"^{_STATUS}(,{_STATUS})*$"


def detail(user: dict, row: dict) -> TicketDetail:
    """A ticket as this caller may see it: internal notes only for support agents and admins."""
    return TicketDetail.from_row(row, show_notes=has_role(user, "clerk"))


@router.get("", response_model=TicketPage, responses=responses(401))
def list_tickets(user: SignedIn, tickets: Tickets,
                 q: str | None = Query(None, max_length=100,
                                       description="Search ID, title, description and customer"),
                 status: str | None = Query(None, pattern=STATUS_LIST, examples=["resolved,closed"],
                                            description="One status, or several separated by commas"),
                 open_only: bool = Query(False, description="Only unresolved tickets: new, in_progress and pending"),
                 priority: str | None = Query(None, pattern=PRIORITY_LIST, examples=["high,critical"],
                                              description="One priority, or several separated by commas"),
                 category_id: str | None = Query(None, pattern=rf"^(none|{ID_DIGITS})$",
                                                 description="A category's id, or none (no category)"),
                 assignee: str | None = Query(None, pattern=rf"^(me|none|{ID_DIGITS})$",
                                              description="me, none (unassigned) or a user_id"),
                 customer_id: RecordId | None = None,
                 mine: bool = Query(False, description="Only tickets I reported"),
                 created_from: date | None = Query(None, description="Created on or after this day (server time zone)"),
                 created_to: date | None = Query(None, description="Created on or before this day"),
                 opened_from: date | None = None,
                 opened_to: date | None = None,
                 sla: Literal["breached", "at_risk", "on_track"] | None = Query(
                     None, description="SLA state of unresolved tickets (targets: GET /sla-targets)"),
                 waiting_on_me: bool = Query(False, description="Agents: my tickets awaiting my reply; "
                                                                "others: my tickets waiting for information from me"),
                 resolved_from: date | None = Query(None, description="Resolved in the app on or after this day"),
                 resolved_to: date | None = None,
                 backlog_on: date | None = Query(None, description="Unresolved at the end of this day"),
                 first_response: Literal["under_1h", "1_4h", "4_24h", "over_24h", "none"] | None = None,
                 resolved_in_app: bool | None = Query(None, description="Moved to resolved or closed in the app"),
                 sort: SortField = "updated_at",
                 order: Literal["asc", "desc"] = "desc",
                 limit: int = Query(20, ge=1, le=100),
                 offset: int = Query(0, ge=0, le=MAX_ID)) -> TicketPage:
    """A page of tickets. Requesters only ever see the tickets they reported. Every dashboard number links here
    with the parameters that show exactly the tickets it counts."""
    given = {"q": q, "status": status, "open_only": open_only, "priority": priority, "category_id": category_id,
             "assignee": assignee, "customer_id": customer_id, "mine": mine, "created_from": created_from,
             "created_to": created_to, "opened_from": opened_from, "opened_to": opened_to, "sla": sla,
             "waiting_on_me": waiting_on_me, "resolved_from": resolved_from, "resolved_to": resolved_to,
             "backlog_on": backlog_on, "first_response": first_response, "resolved_in_app": resolved_in_app}
    params = {k: (str(v).lower() if isinstance(v, bool) else str(v)) for k, v in given.items()
              if v is not None and v is not False or (k == "resolved_in_app" and v is False)}
    query, history = to_ticket_query(params, user["user_id"], sort=sort, order=order, limit=limit, offset=offset)
    rows, total = tickets.search(user, query, history)
    return TicketPage(items=[detail(user, r) for r in rows], total=total, limit=limit, offset=offset,
                      next_offset=next_offset(offset, limit, total))


@router.post("", response_model=TicketDetail, status_code=201, responses=responses(400, 401, 403, 409))
def create_ticket(body: TicketCreate, user: SignedIn, tickets: Tickets, response: Response) -> TicketDetail:
    """Raise a ticket. The ID is generated (T-1000 upwards); the caller is the reporter."""
    row = tickets.create(user, body.model_dump(exclude_unset=True))
    response.headers["Location"] = f"{PATH}/{row['ticket_id']}"
    return detail(user, row)


@router.get("/{ticket_id}", response_model=TicketDetail, responses=responses(401, 404))
def get_ticket(ticket_id: str, user: SignedIn, tickets: Tickets) -> TicketDetail:
    return detail(user, tickets.get(user, ticket_id))


@router.patch("/{ticket_id}", response_model=TicketDetail, responses=responses(400, 401, 403, 404))
def update_ticket(ticket_id: str, body: TicketPatch, user: SignedIn, tickets: Tickets) -> TicketDetail:
    """Change some fields. Requesters may change title, description, category and priority of their own
    open tickets; support agents may also change status, assignee, customer, estimate, opened_on and notes."""
    return detail(user, tickets.update(user, ticket_id, body.changes()))


@router.post("/{ticket_id}/assign", response_model=TicketDetail, responses=responses(400, 401, 403, 404))
def assign_ticket(ticket_id: str, body: AssignIn, user: SignedIn, tickets: Tickets) -> TicketDetail:
    """Assign to a support agent or admin, or unassign with null (support agents and admins)."""
    return detail(user, tickets.update(user, ticket_id, {"assignee_id": body.assignee_id}))


@router.delete("/{ticket_id}", status_code=204, responses=responses(401, 403, 404))
def delete_ticket(ticket_id: str, admin: Admin, tickets: Tickets) -> Response:
    """Delete a ticket and its comments (admins). Its activity history is kept."""
    tickets.delete(admin, ticket_id)
    return Response(status_code=204)


@router.get("/{ticket_id}/comments", response_model=list[CommentOut], responses=responses(401, 404))
def list_comments(ticket_id: str, user: SignedIn, tickets: Tickets) -> list[CommentOut]:
    """The conversation, oldest first."""
    return [CommentOut.from_row(r) for r in tickets.comments(user, ticket_id)]


@router.post("/{ticket_id}/comments", response_model=CommentOut, status_code=201,
             responses=responses(401, 403, 404))
def add_comment(ticket_id: str, body: CommentIn, user: SignedIn, tickets: Tickets,
                response: Response) -> CommentOut:
    comment = tickets.add_comment(user, ticket_id, body.body)
    response.headers["Location"] = f"{PATH}/{ticket_id}/comments"
    return CommentOut.from_row(comment)


@router.get("/{ticket_id}/activity", response_model=list[ActivityOut], responses=responses(401, 404))
def ticket_activity(ticket_id: str, user: SignedIn, tickets: Tickets) -> list[ActivityOut]:
    """Everything that happened to the ticket, newest first."""
    return [ActivityOut.from_row(r) for r in tickets.activity(user, ticket_id)]
