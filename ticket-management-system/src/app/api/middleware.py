"""Cross-cutting HTTP behaviour: a request ID, one log line per request, and security headers."""
import logging
import time
import uuid

from fastapi import FastAPI, Request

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


def register_middleware(app: FastAPI) -> None:
    @app.middleware("http")
    async def request_context(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID", "")[:64] or uuid.uuid4().hex[:12]
        request.state.request_id = request_id
        started = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - started) * 1000
        response.headers["X-Request-ID"] = request_id
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        path = request.url.path
        if path == "/" or path.startswith("/app"):
            response.headers["Content-Security-Policy"] = UI_CSP
        if path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        elif path.startswith("/app"):
            # The UI's modules must come from one release: ask the browser to revalidate each file (a cheap
            # 304 when unchanged), so it never pairs a new page with old cached scripts after an update.
            response.headers.setdefault("Cache-Control", "no-cache")
        log.info("%s %s -> %s in %.1f ms (request %s)", request.method, path, response.status_code,
                 elapsed_ms, request_id)
        return response
