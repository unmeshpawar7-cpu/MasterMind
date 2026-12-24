"""Observability for the API (Module 28): JSON logs, RED metrics and traces, all tied together by IDs.

Wire it in once, at the end of create_app() in src/app/api/main.py:
    observability.instrument(app)          (and: from app import observability)

Every request then gets:
  - a request ID (the caller's X-Request-ID, or a new one), sent back in the X-Request-ID header
  - one JSON log line: method, route, status, duration_ms, request_id, trace_id
  - two metrics at /metrics: http_requests_total and http_request_duration_seconds
  - a trace span, "GET /api/v1/<things>", whose trace ID is in the log line
Spans are printed to the console when OTEL_TRACES_CONSOLE=1; in the cloud an OTLP exporter sends them on.
"""
import json
import logging
import os
import sys
import time
import uuid
from contextvars import ContextVar
from datetime import datetime, timezone

from fastapi import FastAPI, Request, Response
from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import ConsoleSpanExporter, SimpleSpanProcessor
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Counter, Histogram, generate_latest

SERVICE = os.environ.get("OTEL_SERVICE_NAME", "squad-app-api")
request_id_var: ContextVar[str] = ContextVar("request_id", default="-")
log = logging.getLogger("app.http")
METHODS = frozenset(("GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"))
BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0)


def current_trace_id() -> str:
    """The trace ID of the span in progress, as 32 hex characters, or "-" when there is none."""
    ctx = trace.get_current_span().get_span_context()
    return format(ctx.trace_id, "032x") if ctx.is_valid else "-"


class JsonFormatter(logging.Formatter):
    """Turn a log record into one line of JSON."""

    def format(self, record: logging.LogRecord) -> str:
        line = {
            "ts": datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            "service": SERVICE,
            "request_id": request_id_var.get(),
            "trace_id": current_trace_id(),
        }
        line.update(getattr(record, "fields", {}))
        if record.exc_info:
            line["exc"] = self.formatException(record.exc_info)
        return json.dumps(line, default=str)


def setup_logging(level: str | None = None) -> None:
    """One JSON line per log record, on stdout, for the whole process."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel((level or os.environ.get("LOG_LEVEL", "INFO")).upper())
    logging.getLogger("uvicorn.access").disabled = True  # our own line replaces uvicorn's access line
    for noisy in ("httpx", "httpx2", "httpcore"):       # HTTP clients log every call at INFO: keep warnings only
        logging.getLogger(noisy).setLevel(logging.WARNING)


def setup_tracing() -> TracerProvider:
    """The process's tracer provider (set once). OTEL_TRACES_CONSOLE=1 prints every span."""
    current = trace.get_tracer_provider()
    if isinstance(current, TracerProvider):
        return current
    provider = TracerProvider(resource=Resource.create({"service.name": SERVICE}))
    if os.environ.get("OTEL_TRACES_CONSOLE") == "1":
        provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
    trace.set_tracer_provider(provider)
    return provider


def route_label(request: Request) -> str:
    """The route template ("/api/v1/things/{key}"), never the raw path: one time series per route, not per ID."""
    route = request.scope.get("route")
    return getattr(route, "path", None) or "unmatched"


def instrument(app: FastAPI, tracer_provider: TracerProvider | None = None) -> FastAPI:
    """Add request IDs, JSON logs, metrics and traces to app, and a /metrics endpoint."""
    setup_logging()
    provider = tracer_provider or setup_tracing()
    tracer = provider.get_tracer("app.http")
    registry = CollectorRegistry()  # one per app, so tests can build many apps
    requests_total = Counter("http_requests_total", "HTTP requests, by method, route and status",
                             ["method", "route", "status"], registry=registry)
    duration = Histogram("http_request_duration_seconds", "HTTP request duration in seconds",
                         ["method", "route"], buckets=BUCKETS, registry=registry)
    app.state.metrics_registry = registry

    @app.get("/metrics", include_in_schema=False)
    def metrics() -> Response:
        return Response(generate_latest(registry), media_type=CONTENT_TYPE_LATEST)

    @app.middleware("http")
    async def observe(request: Request, call_next):
        rid = request.headers.get("x-request-id", "")[:64] or uuid.uuid4().hex[:16]
        token = request_id_var.set(rid)
        start = time.perf_counter()
        status = 500
        with tracer.start_as_current_span(f"{request.method} {request.url.path}", kind=trace.SpanKind.SERVER) as span:
            try:
                response = await call_next(request)
                status = response.status_code
            except Exception:
                log.exception("unhandled error", extra={"fields": {"method": request.method, "path": request.url.path}})
                raise
            finally:
                seconds = time.perf_counter() - start
                route = route_label(request)
                span.update_name(f"{request.method} {route}")
                span.set_attribute("http.request.method", request.method)
                span.set_attribute("http.route", route)
                span.set_attribute("http.response.status_code", status)
                if route != "/metrics":
                    method = request.method if request.method in METHODS else "OTHER"   # a caller can invent any name
                    requests_total.labels(method, route, str(status)).inc()
                    duration.labels(method, route).observe(seconds)
                    level = logging.ERROR if status >= 500 else logging.WARNING if status >= 400 else logging.INFO
                    log.log(level, "request", extra={"fields": {
                        "method": request.method, "route": route, "status": status,
                        "duration_ms": round(seconds * 1000, 1)}})
                request_id_var.reset(token)
        response.headers["X-Request-ID"] = rid
        return response

    return app
