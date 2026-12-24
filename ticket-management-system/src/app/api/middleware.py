"""Cross-cutting HTTP behaviour: a request ID, one log line per request, and security headers."""
import logging
import uuid

from fastapi import FastAPI, Request
from starlette.exceptions import HTTPException

from app import observability
from app.api.errors import error_response, unexpected_error
from app.config import get_settings

log = logging.getLogger(__name__)

# The UI loads only its own files and talks only to this API (OWASP A02, A05).
UI_CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
          "connect-src 'self'; font-src 'self'; object-src 'none'; base-uri 'none'; "
          "form-action 'self'; frame-ancestors 'none'")
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
}


HSTS = "max-age=31536000; includeSubDomains"


class BodyTooLarge(HTTPException):
    def __init__(self, max_bytes: int):
        super().__init__(413, f"The request body is over the {max_bytes:,}-byte limit")


class BodyLimit:
    """Refuse request bodies over max_bytes (OWASP A04): at once when the declared length is too big, and while
    reading when a body is streamed without a length. Both answer 413 in the API's error shape."""

    def __init__(self, app, max_bytes: int):
        self.app, self.max_bytes = app, max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        length = dict(scope["headers"]).get(b"content-length", b"").decode("latin-1")
        if length.isdigit() and int(length) > self.max_bytes:
            error = BodyTooLarge(self.max_bytes)
            response = error_response(413, "payload_too_large", error.detail)
            return await response(scope, receive, send)
        received = 0

        async def limited_receive():
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    raise BodyTooLarge(self.max_bytes)     # the app's error handlers turn it into the 413 shape
            return message

        await self.app(scope, limited_receive, send)


def register_middleware(app: FastAPI) -> None:
    settings = get_settings()
    production = settings["production"]
    app.add_middleware(BodyLimit, max_bytes=settings["max_body_bytes"])   # innermost: refusals are logged too

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        # Module 28's middleware runs first and sets the request ID; reuse it so every log line has one ID.
        request_id = observability.request_id_var.get()
        if request_id == "-":
            request_id = request.headers.get("X-Request-ID", "")[:64] or uuid.uuid4().hex[:12]
        request.state.request_id = request_id
        if "\x00" in request.url.path or b"%00" in request.scope["query_string"]:   # PostgreSQL text cannot hold it
            response = error_response(422, "validation_error", "The address contains a character that is not allowed")
        else:
            try:
                response = await call_next(request)
            except Exception:  # noqa: BLE001 - answered here, so a 500 also gets the headers below
                response = unexpected_error(request)
        response.headers["X-Request-ID"] = request_id
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        if production:   # behind HTTPS in production: browsers must never fall back to plain HTTP
            response.headers.setdefault("Strict-Transport-Security", HSTS)
        path = request.url.path
        portal = path in ("/", "/help")
        if portal or path.startswith("/app"):
            response.headers["Content-Security-Policy"] = UI_CSP
        if path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        elif portal or path.startswith("/app"):
            # The UI's modules must come from one release: ask the browser to revalidate each file (a cheap
            # 304 when unchanged), so it never pairs a new page with old cached scripts after an update.
            response.headers.setdefault("Cache-Control", "no-cache")
        return response
