"""The Ticket triage API: version 1, now on the database and behind a login (Module 15).

Run it (from the repository root):   uv run uvicorn app.api.main:app --reload
Then open http://127.0.0.1:8000/docs   (the OpenAPI contract; use Authorize to log in)
Needs JWT_SECRET in .env (see .env.example) and users in config/users.json.
"""
from datetime import date
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, ConfigDict, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.repository import SqlRepository                                        # Module 15
from app.api.security import authenticate, create_access_token, require_role, unauthorized  # Module 15
from app.api.store import ID, Store

PREFIX = "/api/v1/tickets"
Status = Literal["new", "in_progress", "resolved"]


# ---------------------------------------------------------------- models (the contract's shapes)

class TicketIn(BaseModel):
    """What a client sends to create one: the same rules as the Module 10 contract."""
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    ticket_id: str = Field(pattern=r"^T-\d{3}$", examples=["T-131"])
    customer: str = Field(min_length=1, max_length=100)
    estimate_hours: float = Field(ge=0)
    opened_on: date
    status: Status = "new"


class TicketUpdate(BaseModel):
    """What a client sends to change one: every field optional, only status and estimate_hours may change."""
    model_config = ConfigDict(extra="forbid")
    status: Status | None = None
    estimate_hours: float | None = Field(None, ge=0)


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


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: list[dict] | None = None


class ErrorBody(BaseModel):
    error: ErrorDetail


NOT_FOUND = {404: {"model": ErrorBody, "description": "No such ticket"}}
CODES = {400: "bad_request", 401: "unauthorized", 403: "forbidden", 404: "not_found",
         405: "method_not_allowed", 409: "conflict"}                                  # Module 15: 401, 403
AUTH = {401: {"model": ErrorBody, "description": "Not logged in"},
        403: {"model": ErrorBody, "description": "Role not allowed"}}                  # Module 15
VIEWER = [Depends(require_role("viewer"))]                                           # Module 15
CLERK = [Depends(require_role("clerk"))]                                             # Module 15


# ---------------------------------------------------------------- errors: one shape for all

def register_error_handlers(app: FastAPI) -> None:
    """Every error leaves the API as {"error": {"code": ..., "message": ..., "details": ...}}."""
    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        body = {"code": CODES.get(exc.status_code, "error"), "message": str(exc.detail)}
        return JSONResponse(status_code=exc.status_code, content={"error": body},
                            headers=getattr(exc, "headers", None))                     # Module 15: keep WWW-Authenticate

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        details = [{"field": ".".join(map(str, e["loc"])), "problem": e["msg"]} for e in exc.errors()]
        body = {"code": "validation_error", "message": "The request is not valid", "details": details}
        return JSONResponse(status_code=422, content={"error": body})


# ---------------------------------------------------------------- the app and its endpoints

def create_app(store: Store | SqlRepository | None = None) -> FastAPI:
    app = FastAPI(title="Ticket triage API", version="1.0.0",
                  description="Version 1 of the ticket API. Built from docs/api-spec-v1.md.")
    app.state.store = store or SqlRepository()                                       # Module 15: the database
    register_error_handlers(app)

    @app.get("/health", tags=["health"])
    def health() -> dict:
        return {"status": "ok"}

    @app.post("/token", tags=["auth"])                                                    # Module 15
    def login(form: OAuth2PasswordRequestForm = Depends()) -> dict:
        """Log in with a username and password (form fields); get a bearer token."""
        user = authenticate(form.username, form.password)
        if user is None:
            raise unauthorized("Wrong username or password")
        return {"access_token": create_access_token(user), "token_type": "bearer"}

    @app.get(PREFIX, response_model=Page, tags=["tickets"], dependencies=VIEWER, responses=AUTH)
    def list_tickets(status: Status | None = None,
                        limit: int = Query(10, ge=1, le=100),
                        offset: int = Query(0, ge=0)) -> Page:
        """A page of tickets, sorted by ID, optionally only one status."""
        rows = app.state.store.list(status)
        page = rows[offset:offset + limit]
        next_offset = offset + limit if offset + limit < len(rows) else None
        return Page(items=page, total=len(rows), limit=limit, offset=offset, next_offset=next_offset)

    @app.get(PREFIX + "/{key}", response_model=TicketOut, responses={**NOT_FOUND, **AUTH}, tags=["tickets"],
             dependencies=VIEWER)
    def get_ticket(key: str) -> dict:
        """One ticket by its ID."""
        row = app.state.store.get(key)
        if row is None:
            raise HTTPException(status_code=404, detail=f"{key} not found")
        return row

    @app.post(PREFIX, response_model=TicketOut, status_code=201, tags=["tickets"], dependencies=CLERK,
              responses={409: {"model": ErrorBody, "description": "That ID already exists"}, **AUTH})
    def create_ticket(body: TicketIn, response: Response) -> dict:
        """Create one ticket. Answers 201 with a Location header, or 409 if the ID exists."""
        try:
            row = app.state.store.add(body.model_dump())
        except KeyError:
            raise HTTPException(status_code=409, detail=f"{body.ticket_id} already exists") from None
        response.headers["Location"] = f"{PREFIX}/{body.ticket_id}"
        return row

    @app.patch(PREFIX + "/{key}", response_model=TicketOut, tags=["tickets"], dependencies=CLERK,
               responses={**NOT_FOUND, 400: {"model": ErrorBody, "description": "Nothing to change"}, **AUTH})
    def update_ticket(key: str, body: TicketUpdate) -> dict:
        """Change the status or estimate_hours of one ticket."""
        changes = body.model_dump(exclude_none=True)
        if not changes:
            raise HTTPException(status_code=400, detail="Send at least one field to change")
        row = app.state.store.update(key, changes)
        if row is None:
            raise HTTPException(status_code=404, detail=f"{key} not found")
        return row

    return app


app = create_app()
