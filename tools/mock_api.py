# Module 11 | Day 5 | File and API ingestion
"""A small REST API for the Module 11 lab, using only the Python standard library.

Start it in a second terminal, from the repository root:
    uv run python tools/mock_api.py --data data/api/tickets_day5.csv
    uv run python tools/mock_api.py --data data/api/tickets_day6.csv      (Day 6: new and changed records)

GET /api/v1/tickets?page=1&page_size=10&updated_since=2026-12-15T06:00:00
    Header: Authorization: Bearer <token>        (the token is lab-token-123 unless you pass --token)
    Answer: {"items": [...], "page": 1, "page_size": 10, "total": 25, "next_page": 2}

Like a real API it is not perfect (turn this off with --no-flaky):
    the first request for page 2 gets 503 Service Unavailable,
    the first request for page 3 gets 429 Too Many Requests with Retry-After: 1.
GET /api/v1/broken always answers 503, to see a client give up.
"""
import argparse
import csv
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

ENDPOINT = "/api/v1/tickets"
NUMBER = "estimate_hours"
DEFAULT_TOKEN = "lab-token-123"


def load_records(path: str) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as f:
        records = list(csv.DictReader(f))
    for record in records:
        record[NUMBER] = float(record[NUMBER])
    # A stable order matters for paging: oldest change first, then by ID.
    return sorted(records, key=lambda r: (r["updated_at"], r["ticket_id"]))


class Handler(BaseHTTPRequestHandler):
    server_version = "MockAPI/1.0"

    def log_message(self, fmt, *args):
        if self.server.quiet:
            return
        print(f"  [api] {self.command} {self.path} -> {args[1] if len(args) > 1 else ''}", flush=True)

    def send(self, status: int, body: dict, headers: dict | None = None):
        data = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        url = urlparse(self.path)
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        if self.headers.get("Authorization") != f"Bearer {self.server.token}":
            return self.send(401, {"error": "missing or wrong token"})
        if url.path == "/api/v1/broken":
            return self.send(503, {"error": "service unavailable"})
        if url.path != ENDPOINT:
            return self.send(404, {"error": f"no such endpoint: {url.path}"})
        try:
            page = int(query.get("page", 1))
            page_size = int(query.get("page_size", 10))
        except ValueError:
            return self.send(400, {"error": "page and page_size must be whole numbers"})
        if page < 1 or not 1 <= page_size <= 50:
            return self.send(400, {"error": "page must be 1 or more; page_size must be 1-50"})

        with self.server.lock:
            first_time = page not in self.server.seen_pages
            self.server.seen_pages.add(page)
        if self.server.flaky and first_time and page == 2:
            return self.send(503, {"error": "service unavailable (simulated)"})
        if self.server.flaky and first_time and page == 3:
            return self.send(429, {"error": "too many requests (simulated)"}, {"Retry-After": "1"})

        records = self.server.records
        since = query.get("updated_since")
        if since:
            records = [r for r in records if r["updated_at"] > since]
        start = (page - 1) * page_size
        items = records[start:start + page_size]
        next_page = page + 1 if start + page_size < len(records) else None
        self.send(200, {"items": items, "page": page, "page_size": page_size,
                        "total": len(records), "next_page": next_page})


def make_server(data: str, port: int = 8765, token: str = DEFAULT_TOKEN,
                flaky: bool = True, quiet: bool = False) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.records = load_records(data)
    server.token = token
    server.flaky = flaky
    server.quiet = quiet
    server.seen_pages = set()
    server.lock = threading.Lock()
    return server


def start_in_background(data: str, **kwargs) -> tuple[ThreadingHTTPServer, str]:
    """Used by check_ingest.py: start on a free port in a thread; returns (server, base_url)."""
    server = make_server(data, port=0, quiet=True, **kwargs)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


def main():
    parser = argparse.ArgumentParser(description="Mock REST API for the Module 11 lab")
    parser.add_argument("--data", required=True)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--token", default=DEFAULT_TOKEN)
    parser.add_argument("--no-flaky", action="store_true")
    args = parser.parse_args()
    server = make_server(args.data, args.port, args.token, flaky=not args.no_flaky)
    print(f"Mock API on http://127.0.0.1:{args.port}{ENDPOINT} "
          f"({len(server.records)} records, flaky={not args.no_flaky}). Ctrl+C to stop.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("stopped")


if __name__ == "__main__":
    main()
