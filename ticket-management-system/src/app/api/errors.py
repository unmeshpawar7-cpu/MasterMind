"""One error shape for the whole API (Module 14): {"error": {"code", "message", "details"}}.

Services raise AppError with an HTTP status and a stable code; the handlers below turn every error,
expected or not, into that shape. Unexpected errors become a 500 with no internal details (OWASP A10).
"""
import logging
from collections.abc import Iterator
from contextlib import contextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import DataError, IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException

log = logging.getLogger(__name__)

CODES = {400: "bad_request", 401: "unauthorized", 403: "forbidden", 404: "not_found",
         405: "method_not_allowed", 409: "conflict", 413: "payload_too_large", 422: "validation_error",
         429: "too_many_requests", 500: "internal_error"}


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: list[dict] | None = None


class ErrorBody(BaseModel):
    error: ErrorDetail


class AppError(Exception):
    """An expected failure with an HTTP status, e.g. AppError(404, "T-999 not found")."""

    def __init__(self, status_code: int, message: str, *, code: str | None = None,
                 details: list[dict] | None = None, headers: dict | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.code = code or CODES.get(status_code, "error")
        self.message = message
        self.details = details
        self.headers = headers


def not_found(what: str) -> AppError:
    return AppError(404, f"{what} not found")


def forbidden(message: str) -> AppError:
    return AppError(403, message)


@contextmanager
def conflict(message: str) -> Iterator[None]:
    """Two requests did the same thing at the same moment and the database refused the second: a 409."""
    try:
        yield
    except IntegrityError:
        raise AppError(409, message) from None


def error_response(status_code: int, code: str, message: str, details: list[dict] | None = None,
                   headers: dict | None = None) -> JSONResponse:
    body = {"code": code, "message": message}
    if details:
        body["details"] = details
    return JSONResponse(status_code=status_code, content={"error": body}, headers=headers)


def responses(*status_codes: int) -> dict:
    """OpenAPI documentation for the error answers an endpoint can give."""
    text = {400: "Bad request", 401: "Not logged in", 403: "Not allowed", 404: "Not found",
            409: "Conflict", 429: "Too many attempts"}
    return {s: {"model": ErrorBody, "description": text.get(s, "Error")} for s in status_codes}


def unexpected_error(request: Request) -> JSONResponse:
    """Log the exception being handled, once, and answer 500 without internal details."""
    request_id = getattr(request.state, "request_id", "-")
    log.exception("unexpected error in %s %s (request %s)", request.method, request.url.path, request_id)
    return error_response(500, "internal_error", f"Something went wrong (request {request_id})")


def register_error_handlers(app: FastAPI) -> None:
    """Every error leaves the API as {"error": {"code": ..., "message": ..., "details": ...}}."""

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        return error_response(exc.status_code, CODES.get(exc.status_code, "error"), str(exc.detail),
                              headers=getattr(exc, "headers", None))  # keeps WWW-Authenticate (Module 15)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        details = [{"field": ".".join(map(str, e["loc"])), "problem": e["msg"]} for e in exc.errors()]
        return error_response(422, "validation_error", "The request is not valid", details)

    @app.exception_handler(AppError)
    async def app_error(request: Request, exc: AppError):
        return error_response(exc.status_code, exc.code, exc.message, exc.details, exc.headers)

    @app.exception_handler(DataError)
    async def cannot_be_stored(request: Request, exc: DataError):
        # The request models refuse such values first; this is the net below them.
        log.warning("the database refused a value in %s %s", request.method, request.url.path)
        return error_response(422, "validation_error", "The request holds a value that cannot be stored")

    @app.exception_handler(Exception)
    async def outside_the_middleware(request: Request, exc: Exception):
        return unexpected_error(request)
