"""Module 28, Lab A: one JSON log line per request, with a request ID."""
import json
import logging
import sys

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import observability


def make_app() -> FastAPI:
    app = FastAPI()

    @app.get("/items/{key}")
    def get_item(key: str):
        logging.getLogger("app.items").info("looked up %s", key)
        return {"key": key}

    return observability.instrument(app)


def json_lines(text: str) -> list[dict]:
    return [json.loads(line) for line in text.splitlines() if line.startswith("{")]


def test_formatter_writes_one_json_object_per_record():
    record = logging.LogRecord("app.test", logging.WARNING, __file__, 1, "low stock: %s", ("SKU-01",), None)
    line = json.loads(observability.JsonFormatter().format(record))
    assert line["level"] == "WARNING" and line["msg"] == "low stock: SKU-01" and line["logger"] == "app.test"
    assert line["ts"].startswith("20") and ("+00:00" in line["ts"] or line["ts"].endswith("Z"))
    assert {"service", "request_id", "trace_id"} <= set(line)


def test_fields_are_merged_into_the_line():
    record = logging.LogRecord("app.test", logging.INFO, __file__, 1, "request", (), None)
    record.fields = {"route": "/x", "status": 201}
    line = json.loads(observability.JsonFormatter().format(record))
    assert line["route"] == "/x" and line["status"] == 201


def test_exceptions_are_kept():
    try:
        1 / 0
    except ZeroDivisionError:
        record = logging.LogRecord("app.test", logging.ERROR, __file__, 1, "failed", (), sys.exc_info())
    line = json.loads(observability.JsonFormatter().format(record))
    assert "ZeroDivisionError" in line["exc"]


def test_request_id_is_echoed_and_logged(capsys):
    client = TestClient(make_app())
    res = client.get("/items/A-1", headers={"X-Request-ID": "abc123"})
    assert res.headers["X-Request-ID"] == "abc123"
    lines = json_lines(capsys.readouterr().out)
    access = [l for l in lines if l.get("msg") == "request"]
    assert access, "no JSON line with msg 'request' on stdout"
    assert access[-1]["request_id"] == "abc123" and access[-1]["status"] == 200 and access[-1]["method"] == "GET"
    assert isinstance(access[-1]["duration_ms"], (int, float))
    inner = [l for l in lines if l.get("msg") == "looked up A-1"]
    assert inner and inner[0]["request_id"] == "abc123", "log lines inside the request must carry its ID"


def test_a_request_id_is_made_when_none_is_sent(capsys):
    res = TestClient(make_app()).get("/items/B-2")
    rid = res.headers["X-Request-ID"]
    assert len(rid) >= 8
    access = [l for l in json_lines(capsys.readouterr().out) if l.get("msg") == "request"]
    assert access[-1]["request_id"] == rid
