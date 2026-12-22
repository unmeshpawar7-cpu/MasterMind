"""Blue-green and canary releases on one machine (Module 29), on top of the Module 27 staging stack.

  uv run python tools/release.py up                       start staging, the idle copy and the router (:8080)
  uv run python tools/release.py status                   which color is live, which images, the traffic split
  uv run python tools/release.py release --image TAG      deploy TAG to the idle color, smoke it, canary 10/50/100
  uv run python tools/release.py rollback                 send all traffic back to the other color
  uv run python tools/release.py down                     stop everything (and delete the staging volume)
Drill only:  --break deploys TAG with a wrong database password (a bad configuration);
             --skip-smoke skips the smoke test, so only the canary can catch a bad release.
Ports: blue api :8001, green api :8002, router :8080.
"""
import argparse
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from app.release_plan import STEPS, decide, other, smoke_checks, traffic  # noqa: E402

COMPOSE = ["docker", "compose", "-f", "compose.yaml", "-f", "compose.staging.yaml", "-f", "compose.release.yaml", "--profile", "release"]
SERVICE = {"blue": "api", "green": "api-green"}
PORT = {"blue": 8001, "green": 8002}
ROUTER = "http://localhost:8080"
FOLDER = Path("deploy/release")
STATE, TRAFFIC = FOLDER / "state.json", FOLDER / "traffic.json"


def plural() -> str:
    data = sorted(Path("data").glob("*_db.csv"))
    return data[0].name.replace("_db.csv", "") if data else "records"


def load_state() -> dict:
    if STATE.exists():
        return json.loads(STATE.read_text())
    return {"live": "blue", "images": {"blue": "squad-app-api:dev", "green": "squad-app-api:dev"}}


def save(state: dict, weights: dict | None = None) -> None:
    FOLDER.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, indent=2) + "\n")
    if weights is not None:
        TRAFFIC.write_text(json.dumps(weights) + "\n")


def http(base: str, path: str, data=None, headers=None) -> tuple[int, str]:
    req = urllib.request.Request(base + path, data=data, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=15) as res:
            return res.status, res.read().decode()
    except urllib.error.HTTPError as err:
        return err.code, err.read().decode()
    except (urllib.error.URLError, OSError) as err:
        return 599, str(err)


def counts(color: str) -> tuple[int, int]:
    """(requests, 5xx) so far on one color, from its /metrics (Module 28)."""
    status, text = http(f"http://localhost:{PORT[color]}", "/metrics")
    total = errors = 0
    for line in text.splitlines() if status == 200 else []:
        if line.startswith("http_requests_total{") and 'route="/metrics"' not in line:
            n = int(float(line.rsplit(" ", 1)[1]))
            total += n
            errors += n if 'status="5' in line else 0
    return total, errors


def compose(*args: str, env: dict | None = None) -> int:
    return subprocess.run(COMPOSE + list(args), env={**os.environ, **(env or {})}).returncode


def cmd_up(_a) -> int:
    state = load_state()
    save(state, json.loads(TRAFFIC.read_text()) if TRAFFIC.exists() else traffic(state["live"], 100))
    env = {"BLUE_IMAGE": state["images"]["blue"], "GREEN_IMAGE": state["images"]["green"]}
    return compose("up", "-d", "--wait", "--no-build", env=env)


def cmd_status(_a) -> int:
    state = load_state()
    print(f"live: {state['live']}   images: blue={state['images']['blue']}  green={state['images']['green']}")
    print(f"traffic: {TRAFFIC.read_text().strip() if TRAFFIC.exists() else 'not set'}")
    return 0


def cmd_rollback(_a) -> int:
    """Back to the previous version: the other color takes all traffic and becomes live."""
    state = load_state()
    back = other(state["live"])
    state["live"] = back
    save(state, traffic(back, 100))
    print(f"ROLLED BACK: all traffic to {back} ({state['images'][back]})")
    return 0


def send(token: str, n: int) -> int:
    """n requests through the router, as a user would; returns how many the user saw fail (5xx)."""
    failed = 0
    for _ in range(n):
        status, _ = http(ROUTER, f"/api/v1/{plural()}?limit=1",
                         headers={"Authorization": f"Bearer {token}", "X-Request-ID": uuid.uuid4().hex[:16]})
        failed += status >= 500
    return failed


def cmd_release(a) -> int:
    state = load_state()
    live, new = state["live"], other(state["live"])
    started = time.time()
    print(f"live: {live} ({state['images'][live]}); releasing {a.image} to {new}")
    env = {f"{new.upper()}_IMAGE": a.image, f"{live.upper()}_IMAGE": state["images"][live]}
    if a.broken:
        env[f"{new.upper()}_DB_SECRET"] = "jwt_secret"  # the drill's bad configuration: the wrong password file
        print("  (drill: this release has a wrong database password)")
    if subprocess.run(["docker", "image", "inspect", a.image], capture_output=True).returncode != 0:
        print(f"ABORTED: no image {a.image} on this machine (docker tag squad-app-api:dev {a.image})")
        return 2
    save(state, traffic(live, 100))
    if compose("up", "-d", "--wait", "--no-deps", "--no-build", "--force-recreate", SERVICE[new], env=env) != 0:
        print(f"ABORTED: {new} did not become healthy")
        return 2
    base = f"http://localhost:{PORT[new]}"
    if a.skip_smoke:
        print("smoke: skipped (drill)")
    else:
        problems = smoke_checks(lambda p, data=None, headers=None: http(base, p, data, headers), plural())
        if problems:
            print(f"smoke: FAILED ({'; '.join(problems)})\nABORTED: {new} got no traffic; {live} still serves 100%")
            return 2
        print("smoke: ok (health, login, list)")
    status, body = http(ROUTER, "/token", data=urllib.parse.urlencode({"username": "vera", "password": "vera-pass-1"}).encode())
    token = json.loads(body)["access_token"]
    user_errors = 0
    for pct in STEPS:
        save(state, traffic(new, pct))
        before = counts(new)
        decision, sent = "wait", 0
        while decision == "wait" and sent < 400:
            user_errors += send(token, 20)
            sent += 20
            after = counts(new)
            decision = decide(after[0] - before[0], after[1] - before[1], a.max_error_share)
        reqs, errs = after[0] - before[0], after[1] - before[1]
        print(f"canary {pct:3}%: {new} served {reqs}, {errs} failed -> {decision}")
        if decision != "promote":
            save(state, traffic(live, 100))
            print(f"ROLLED BACK: all traffic to {live}; users saw {user_errors} errors; {time.time() - started:.0f} s")
            return 1
    state["live"] = new
    state["images"][new] = a.image
    save(state, traffic(new, 100))
    print(f"PROMOTED: {new} ({a.image}) serves 100%; users saw {user_errors} errors; {time.time() - started:.0f} s")
    return 0


def cmd_down(_a) -> int:
    return compose("down", "-v")


def main() -> int:
    p = argparse.ArgumentParser(description="Blue-green and canary releases")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("up"), sub.add_parser("status"), sub.add_parser("rollback"), sub.add_parser("down")
    r = sub.add_parser("release")
    r.add_argument("--image", required=True)
    r.add_argument("--break", dest="broken", action="store_true")
    r.add_argument("--skip-smoke", action="store_true")
    r.add_argument("--max-error-share", type=float, default=0.02)
    a = p.parse_args()
    return {"up": cmd_up, "status": cmd_status, "rollback": cmd_rollback, "down": cmd_down, "release": cmd_release}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
