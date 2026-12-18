"""The Ticket triage API: version 1.

Run it (from the repository root):   uv run uvicorn app.api.main:app --reload
Then open http://127.0.0.1:8000/docs   (the OpenAPI contract, as a page you can try out)
"""
from datetime import date
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.store import ID, Store

PREFIX = "/api/v1/tickets"
Status = Literal["new", "in_progress", "resolved"]


# ---------------------------------------------------------------- models (the contract's shapes)

class TicketIn(BaseModel):
    """What a client sends to create one: the same rules as the Module 10 contract."""
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    # TODO 1: give each field its rule, as in Module 10's contract:
    #   ticket_id: Field(pattern=r"^T-\d{3}$", examples=["T-131"])
    #   customer: Field(min_length=1, max_length=100)     estimate_hours: Field(ge=0)
    #   status: Status = "new"   (a default: new records start there)
    ticket_id: str = Field(pattern=r"^T-\d{3}$", examples=["T-131"])
    customer: str = Field(min_length=1, max_length=100)
    estimate_hours: float = Field(ge=0)
    opened_on: date
    status: Status = "new"


class TicketUpdate(BaseModel):
    """What a client sends to change one: every field optional, only status and estimate_hours may change."""
    model_config = ConfigDict(extra="forbid")
    # TODO 1 (continued): status: Status | None = None   and   estimate_hours: float | None = Field(None, ge=0)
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
CODES = {400: "bad_request", 404: "not_found", 405: "method_not_allowed", 409: "conflict"}


# ---------------------------------------------------------------- errors: one shape for all

def register_error_handlers(app: FastAPI) -> None:
    """Every error leaves the API as {"error": {"code": ..., "message": ..., "details": ...}}."""
    # TODO 6 (Day 8): add two handlers with @app.exception_handler(...):
    #   StarletteHTTPException -> JSONResponse(status_code=exc.status_code, content={"error":
    #       {"code": CODES.get(exc.status_code, "error"), "message": str(exc.detail)}})
    #   RequestValidationError -> status 422, {"error": {"code": "validation_error",
    #       "message": "The request is not valid", "details": [{"field": ".".join(map(str, e["loc"])),
    #       "problem": e["msg"]} for e in exc.errors()]}}
    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        body = {"code": CODES.get(exc.status_code, "error"), "message": str(exc.detail)}
        return JSONResponse(status_code=exc.status_code, content={"error": body})

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        details = [{"field": ".".join(map(str, e["loc"])), "problem": e["msg"]} for e in exc.errors()]
        body = {"code": "validation_error", "message": "The request is not valid", "details": details}
        return JSONResponse(status_code=422, content={"error": body})


# ---------------------------------------------------------------- the app and its endpoints

def create_app(store: Store | None = None) -> FastAPI:
    app = FastAPI(title="Ticket triage API", version="1.0.0",
                  description="Version 1 of the ticket API. Built from docs/api-spec-v1.md.")
    app.state.store = store or Store.from_csv()
    register_error_handlers(app)

    @app.get("/health", tags=["health"])
    def health() -> dict:
        return {"status": "ok"}

    @app.get(PREFIX, response_model=Page, tags=["tickets"])
    def list_tickets(status: Status | None = None,
                        limit: int = Query(10, ge=1, le=100),
                        offset: int = Query(0, ge=0)) -> Page:
        """A page of tickets, sorted by ID, optionally only one status."""
        # TODO 5 (Day 8): rows = app.state.store.list(status); take rows[offset:offset + limit];
        #   next_offset = offset + limit if there are more rows after this page, else None;
        #   return Page(items=..., total=len(rows), limit=limit, offset=offset, next_offset=...)
        rows = app.state.store.list(status)
        page = rows[offset:offset + limit]
        next_offset = offset + limit if offset + limit < len(rows) else None
        return Page(items=page, total=len(rows), limit=limit, offset=offset, next_offset=next_offset)

    @app.get(PREFIX + "/{key}", response_model=TicketOut, responses=NOT_FOUND, tags=["tickets"])
    def get_ticket(key: str) -> dict:
        """One ticket by its ID."""
        # TODO 2: row = app.state.store.get(key); if it is None:
        #   raise HTTPException(status_code=404, detail=f"{key} not found"). Otherwise return row.
        row = app.state.store.get(key)
        if row is None:
            raise HTTPException(status_code=404, detail=f"{key} not found")
        return row

    @app.post(PREFIX, response_model=TicketOut, status_code=201, tags=["tickets"],
              responses={409: {"model": ErrorBody, "description": "That ID already exists"}})
    def create_ticket(body: TicketIn, response: Response) -> dict:
        """Create one ticket. Answers 201 with a Location header, or 409 if the ID exists."""
        # TODO 3: try: row = app.state.store.add(body.model_dump())
        #   except KeyError: raise HTTPException(status_code=409, detail=f"{body.ticket_id} already exists")
        #   Set response.headers["Location"] = f"{PREFIX}/{body.ticket_id}" and return row.
        try:
            row = app.state.store.add(body.model_dump())
        except KeyError:
            raise HTTPException(status_code=409, detail=f"{body.ticket_id} already exists") from None
        response.headers["Location"] = f"{PREFIX}/{body.ticket_id}"
        return row

    @app.patch(PREFIX + "/{key}", response_model=TicketOut, tags=["tickets"],
               responses={**NOT_FOUND, 400: {"model": ErrorBody, "description": "Nothing to change"}})
    def update_ticket(key: str, body: TicketUpdate) -> dict:
        """Change the status or estimate_hours of one ticket."""
        # TODO 4: changes = body.model_dump(exclude_none=True); if it is empty:
        #   raise HTTPException(400, "Send at least one field to change").
        #   row = app.state.store.update(key, changes); 404 (as in TODO 2) if None; return row.
        changes = body.model_dump(exclude_none=True)
        if not changes:
            raise HTTPException(status_code=400, detail="Send at least one field to change")
        row = app.state.store.update(key, changes)
        if row is None:
            raise HTTPException(status_code=404, detail=f"{key} not found")
        return row

    return app


app = create_app()
