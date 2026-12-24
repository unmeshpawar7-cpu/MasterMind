"""API version 1: the course contract (Modules 14 and 15), kept exactly as published in docs/api-spec-v1.md.

v1 never renames or removes anything; ticket management lives in v2 next to it.
Note for v1 clients: tickets managed through v2 can carry the statuses "pending" and "closed".
"""
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import Auth
from app.api.errors import ErrorBody
from app.api.limits import Hours, SafeText
from app.api.security import create_access_token, require_role

PREFIX = "/api/v1/tickets"
Status = Literal["new", "in_progress", "resolved"]


# ---------------------------------------------------------------- models (the contract's shapes)

class TicketIn(SafeText):
    """What a client sends to create one: the same rules as the Module 10 contract."""
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    ticket_id: str = Field(pattern=r"^T-\d{3}$", examples=["T-131"])
    customer: str = Field(min_length=1, max_length=100)
    estimate_hours: Hours
    opened_on: date
    status: Status = "new"


class TicketUpdate(BaseModel):
    """What a client sends to change one: every field optional, only status and estimate_hours may change."""
    model_config = ConfigDict(extra="forbid")
    status: Status | None = None
    estimate_hours: Hours | None = None


class TicketOut(BaseModel):
    """What the API sends back."""
    ticket_id: str
    customer: str
    estimate_hours: float
    opened_on: date
    status: str


class Page(BaseModel):
    items: list[TicketOut]
    total: int
    limit: int
    offset: int
    next_offset: int | None


NOT_FOUND = {404: {"model": ErrorBody, "description": "No such ticket"}}
AUTH = {401: {"model": ErrorBody, "description": "Not logged in"},
        403: {"model": ErrorBody, "description": "Role not allowed"}}
VIEWER = [Depends(require_role("viewer"))]
Clerk = Annotated[dict, Depends(require_role("clerk"))]

router = APIRouter()


@router.post("/token", tags=["auth"])
def login(auth: Auth, form: OAuth2PasswordRequestForm = Depends()) -> dict:
    """Log in with a username and password (form fields); get a bearer token. Used by /docs (Authorize)."""
    account = auth.login(form.username, form.password)
    return {"access_token": create_access_token(account), "token_type": "bearer"}


@router.get(PREFIX, response_model=Page, tags=["v1: tickets"], dependencies=VIEWER, responses=AUTH)
def list_tickets(request: Request,
                 status: Status | None = None,
                 limit: int = Query(10, ge=1, le=100),
                 offset: int = Query(0, ge=0)) -> Page:
    """A page of tickets, sorted by ID, optionally only one status."""
    rows = request.app.state.store.list(status)
    page = rows[offset:offset + limit]
    next_offset = offset + limit if offset + limit < len(rows) else None
    return Page(items=page, total=len(rows), limit=limit, offset=offset, next_offset=next_offset)


@router.get(PREFIX + "/{key}", response_model=TicketOut, responses={**NOT_FOUND, **AUTH}, tags=["v1: tickets"],
            dependencies=VIEWER)
def get_ticket(key: str, request: Request) -> dict:
    """One ticket by its ID."""
    row = request.app.state.store.get(key)
    if row is None:
        raise HTTPException(status_code=404, detail=f"{key} not found")
    return row


@router.post(PREFIX, response_model=TicketOut, status_code=201, tags=["v1: tickets"],
             responses={409: {"model": ErrorBody, "description": "That ID already exists"}, **AUTH})
def create_ticket(body: TicketIn, request: Request, response: Response, user: Clerk) -> dict:
    """Create one ticket. Answers 201 with a Location header, or 409 if the ID exists."""
    try:
        row = request.app.state.store.add(body.model_dump(), actor_id=user.get("user_id"))
    except KeyError:
        raise HTTPException(status_code=409, detail=f"{body.ticket_id} already exists") from None
    response.headers["Location"] = f"{PREFIX}/{body.ticket_id}"
    return row


@router.patch(PREFIX + "/{key}", response_model=TicketOut, tags=["v1: tickets"],
              responses={**NOT_FOUND, 400: {"model": ErrorBody, "description": "Nothing to change"}, **AUTH})
def update_ticket(key: str, body: TicketUpdate, request: Request, user: Clerk) -> dict:
    """Change the status or estimate_hours of one ticket."""
    changes = body.model_dump(exclude_none=True)
    if not changes:
        raise HTTPException(status_code=400, detail="Send at least one field to change")
    row = request.app.state.store.update(key, changes, actor_id=user.get("user_id"))
    if row is None:
        raise HTTPException(status_code=404, detail=f"{key} not found")
    return row
