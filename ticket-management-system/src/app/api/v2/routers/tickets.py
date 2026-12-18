"""Tickets, their comments and their history."""
from typing import Literal

from fastapi import APIRouter, Query, Response

from app.api.deps import Admin, SignedIn, Tickets
from app.api.errors import responses
from app.api.security import has_role
from app.api.repositories.tickets import SORTS, TicketQuery
from app.api.v2.schemas import (ActivityOut, AssignIn, CommentIn, CommentOut, Priority, Status, TicketCreate,
                                TicketDetail, TicketPage, TicketPatch, next_offset)

router = APIRouter(prefix="/tickets", tags=["v2: tickets"])
PATH = "/api/v2/tickets"
SortField = Literal[tuple(SORTS)]


def detail(user: dict, row: dict) -> TicketDetail:
    """A ticket as this caller may see it: internal notes only for support agents and admins."""
    return TicketDetail.from_row(row, show_notes=has_role(user, "clerk"))


@router.get("", response_model=TicketPage, responses=responses(401))
def list_tickets(user: SignedIn, tickets: Tickets,
                 q: str | None = Query(None, max_length=100,
                                       description="Search ID, title, description and customer"),
                 status: Status | None = None,
                 open_only: bool = Query(False, description="Only new, in_progress and pending"),
                 priority: Priority | None = None,
                 category_id: int | None = None,
                 assignee: str | None = Query(None, pattern=r"^(me|none|\d+)$",
                                              description="me, none (unassigned) or a user_id"),
                 mine: bool = Query(False, description="Only tickets I reported"),
                 sort: SortField = "updated_at",
                 order: Literal["asc", "desc"] = "desc",
                 limit: int = Query(20, ge=1, le=100),
                 offset: int = Query(0, ge=0)) -> TicketPage:
    """A page of tickets. Requesters only ever see the tickets they reported."""
    query = TicketQuery(q=q, status=status, open_only=open_only, priority=priority, category_id=category_id,
                        reporter_id=user["user_id"] if mine else None, sort=sort, order=order,
                        limit=limit, offset=offset)
    if assignee == "none":
        query.unassigned = True
    elif assignee == "me":
        query.assignee_id = user["user_id"]
    elif assignee is not None:
        query.assignee_id = int(assignee)
    rows, total = tickets.search(user, query)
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
