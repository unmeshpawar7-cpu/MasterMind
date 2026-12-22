"""A tiny traffic router for blue-green and canary releases (Module 29). Standard library only.

Runs in the app image:  python -m app.router      (listens on ROUTER_PORT, default 8080)
Every request goes to blue or green by the weights in TRAFFIC_FILE, e.g. {"blue": 90, "green": 10}; the file is
read on every request, so changing it moves traffic at once. The same X-Request-ID always goes the same way.
The response says who served it in X-Served-By. GET /router/status shows the weights.
In the cloud, a load balancer's weighted target groups (or the platform's traffic split) do this job.
"""
import json
import os
import urllib.error
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from app.release_plan import pick

TARGETS = {"blue": os.environ.get("ROUTER_BLUE", "http://api:8000"), "green": os.environ.get("ROUTER_GREEN", "http://api-green:8000")}
TRAFFIC_FILE = os.environ.get("TRAFFIC_FILE", "/release/traffic.json")
HOP = {"connection", "keep-alive", "transfer-encoding", "te", "upgrade", "proxy-authorization", "host", "content-length"}


def weights() -> dict[str, int]:
    try:
        with open(TRAFFIC_FILE, encoding="utf-8") as f:
            return {k: int(v) for k, v in json.load(f).items()}
    except (OSError, ValueError):
        return {"blue": 100, "green": 0}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):  # quiet: the apps behind us log every request
        pass

    def _send(self, status: int, headers: list[tuple[str, str]], body: bytes) -> None:
        self.send_response(status)
        for k, v in headers:
            if k.lower() not in HOP:
                self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _route(self) -> None:
        if self.path == "/router/status":
            body = json.dumps({"weights": weights(), "targets": TARGETS}).encode()
            return self._send(200, [("Content-Type", "application/json")], body)
        length = int(self.headers.get("Content-Length") or 0)
        data = self.rfile.read(length) if length else None
        rid = self.headers.get("X-Request-ID") or uuid.uuid4().hex[:16]
        color = pick(weights(), rid)
        headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP}
        headers["X-Request-ID"] = rid
        req = urllib.request.Request(TARGETS[color] + self.path, data=data, headers=headers, method=self.command)
        try:
            with urllib.request.urlopen(req, timeout=15) as res:
                status, out, body = res.status, list(res.headers.items()), res.read()
        except urllib.error.HTTPError as err:
            status, out, body = err.code, list(err.headers.items()), err.read()
        except (urllib.error.URLError, OSError) as err:
            status, out, body = 502, [("Content-Type", "application/json")], json.dumps({"error": f"{color} unreachable: {err}"}).encode()
        self._send(status, out + [("X-Served-By", color)], body)

    do_GET = do_POST = do_PATCH = do_PUT = do_DELETE = _route


def main() -> None:
    port = int(os.environ.get("ROUTER_PORT", "8080"))
    print(json.dumps({"msg": "router listening", "port": port, "targets": TARGETS}), flush=True)
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
