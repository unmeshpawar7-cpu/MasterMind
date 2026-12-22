"""Module 28, Lab B: RED metrics by route, and traces linked to logs."""
import json

from fastapi import FastAPI
from fastapi.testclient import TestClient
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app import observability


def make(exporter=None):
    app = FastAPI()

    @app.get("/items/{key}")
    def get_item(key: str):
        return {"key": key}

    @app.get("/boom")
    def boom():
        raise RuntimeError("database went away")

    provider = TracerProvider()
    if exporter is not None:
        provider.add_span_processor(SimpleSpanProcessor(exporter))
    return TestClient(observability.instrument(app, tracer_provider=provider), raise_server_exceptions=False)


def test_requests_are_counted_by_route_template_not_by_id():
    client = make()
    client.get("/items/A-1")
    client.get("/items/B-2")
    text = client.get("/metrics").text
    assert 'http_requests_total{method="GET",route="/items/{key}",status="200"} 2.0' in text
    assert "A-1" not in text and "B-2" not in text, "an ID in a label makes one time series per ID"


def test_unknown_urls_share_one_label():
    client = make()
    client.get("/nope/1")
    client.get("/nope/2")
    assert 'route="unmatched",status="404"} 2.0' in client.get("/metrics").text


def test_errors_and_durations_are_recorded():
    client = make()
    assert client.get("/boom").status_code == 500
    text = client.get("/metrics").text
    assert 'http_requests_total{method="GET",route="/boom",status="500"} 1.0' in text
    assert 'http_request_duration_seconds_count{method="GET",route="/boom"} 1.0' in text


def test_metrics_endpoint_does_not_count_itself():
    client = make()
    client.get("/metrics")
    assert 'route="/metrics"' not in client.get("/metrics").text


def test_one_span_per_request_named_by_route():
    exporter = InMemorySpanExporter()
    client = make(exporter)
    client.get("/items/A-1")
    spans = exporter.get_finished_spans()
    server = [s for s in spans if s.name == "GET /items/{key}"]
    assert server, f"spans: {[s.name for s in spans]}"
    assert server[0].attributes["http.response.status_code"] == 200


def test_log_lines_carry_the_trace_id(capsys):
    exporter = InMemorySpanExporter()
    client = make(exporter)
    client.get("/items/A-1")
    span = [s for s in exporter.get_finished_spans() if s.name == "GET /items/{key}"][0]
    lines = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l.startswith("{")]
    access = [l for l in lines if l.get("msg") == "request"][-1]
    assert access["trace_id"] == format(span.context.trace_id, "032x")


def test_server_errors_are_logged_as_errors(capsys):
    make().get("/boom")
    lines = [json.loads(l) for l in capsys.readouterr().out.splitlines() if l.startswith("{")]
    access = [l for l in lines if l.get("msg") == "request"][-1]
    assert access["level"] == "ERROR" and access["status"] == 500
    assert any("database went away" in l.get("exc", "") for l in lines)
