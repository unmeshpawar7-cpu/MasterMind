"""The timed solo incident (Module 30): break your own staging stack, then find out why and fix it.

  uv run python tools/incident.py start --who YOURNAME      take a backup, break something, start the clock
  uv run python tools/incident.py verify --who YOURNAME     is the service back? (stops the clock when it is)
  uv run python tools/incident.py status --who YOURNAME     how long since it started
Facilitator only:  start --scenario N (1-4, or 0 for the demo)   reset --who NAME (undo the break)
Needs the release stack from Module 29 running:  uv run python tools/release.py up
Each person gets one of four incidents, chosen from their name. Work alone; use your runbook, the logs
(tools/logq.py), /metrics, tools/release.py and tools/backup.py. Write your notes in docs/incidents/YOURNAME-incident.md.
"""
import argparse
import base64
import csv
import hashlib
import json
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import backup  # noqa: E402

ROUTER = "http://localhost:8080"
COMPOSE = ["docker", "compose", "-f", "compose.yaml", "-f", "compose.staging.yaml", "-f", "compose.release.yaml", "--profile", "release"]
SERVICE = {"blue": "api", "green": "api-green"}
STATE_DIR = Path(".incident")
REPORTS = {
    0: "Nothing in the app loads at all.",
    1: "Changing the status of a record fails with an error. Reading still works.",
    2: "Nothing loads in the app any more, but the health check says the API is fine.",
    3: "The app fails about every other click.",
    4: "About half of our records have disappeared. Nobody sees an error.",
}


def slug(who: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", who.lower()).strip("-")
    if not s:
        raise SystemExit("give your name: --who yourname")
    return s


def scenario_for(who: str) -> int:
    return int(hashlib.sha256(slug(who).encode()).hexdigest(), 16) % 4 + 1


def state_path(who: str) -> Path:
    return STATE_DIR / f"{slug(who)}.state"


def load(who: str) -> dict:
    p = state_path(who)
    if not p.exists():
        raise SystemExit(f"no incident started for {who}: tools/incident.py start --who {who}")
    return json.loads(base64.b64decode(p.read_text()))


def save(who: str, state: dict) -> None:
    STATE_DIR.mkdir(exist_ok=True)
    state_path(who).write_text(base64.b64encode(json.dumps(state).encode()).decode() + "\n")


def data_file() -> Path:
    return sorted(Path("data").glob("*_db.csv"))[0]


def plural() -> str:
    return data_file().name.replace("_db.csv", "")


def table() -> str:
    for f in Path("migrations/versions").glob("*.py"):
        m = re.search(r'op\.add_column\(\s*"(\w+)",\s*sa\.Column\("priority"', f.read_text())
        if m:
            return m.group(1)
    return plural()


def release_state() -> dict:
    p = Path("deploy/release/state.json")
    return json.loads(p.read_text()) if p.exists() else {"live": "blue", "images": {"blue": "squad-app-api:dev", "green": "squad-app-api:dev"}}


def http(path, data=None, headers=None, method=None, base=ROUTER) -> tuple[int, str]:
    req = urllib.request.Request(base + path, data=data, headers=headers or {}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as res:
            return res.status, res.read().decode()
    except urllib.error.HTTPError as err:
        return err.code, err.read().decode()
    except (urllib.error.URLError, OSError) as err:
        return 599, str(err)


def token(user: str, password: str) -> str | None:
    for _ in range(6):  # the router may send a login to a broken copy
        status, body = http("/token", data=urllib.parse.urlencode({"username": user, "password": password}).encode())
        if status == 200:
            return json.loads(body)["access_token"]
    return None


def compose(*args, env=None) -> None:
    import os
    subprocess.run(COMPOSE + list(args), env={**os.environ, **(env or {})}, capture_output=True, check=True)


def write_traffic(weights: dict) -> None:
    Path("deploy/release/traffic.json").write_text(json.dumps(weights) + "\n")


def break_it(n: int) -> None:
    rs = release_state()
    live, idle = rs["live"], ("green" if rs["live"] == "blue" else "blue")
    if n == 0:
        compose("stop", SERVICE[live])
    elif n == 1:
        backup.in_db(f"psql -h localhost -U app -d app -qc 'REVOKE UPDATE ON {table()} FROM app_rw'")
    elif n == 2:
        env = {f"{idle.upper()}_IMAGE": rs["images"][live], f"{idle.upper()}_DB_SECRET": "jwt_secret"}
        compose("up", "-d", "--wait", "--no-deps", "--no-build", "--force-recreate", SERVICE[idle], env=env)
        rs["live"], rs["images"][idle] = idle, rs["images"][live]
        Path("deploy/release/state.json").write_text(json.dumps(rs, indent=2) + "\n")
        write_traffic({idle: 100, live: 0})
    elif n == 3:
        compose("stop", SERVICE[idle])
        write_traffic({"blue": 50, "green": 50})
    elif n == 4:
        t = table()
        key = next(iter(csv.DictReader(open(data_file(), encoding="utf-8"))))
        idcol = list(key)[0]
        backup.in_db(f"psql -h localhost -U app -d app -qc \"DELETE FROM {t} WHERE {idcol} IN "
                     f"(SELECT {idcol} FROM {t} ORDER BY {idcol} DESC LIMIT (SELECT count(*) / 2 FROM {t}))\"")


def wait_healthy() -> None:
    import time
    for _ in range(60):
        if all(http("/health", base=f"http://localhost:{port}")[0] == 200 for port in (8001, 8002)):
            return
        time.sleep(1)


def reset(n: int, st: dict) -> None:
    """Facilitator: undo the break (the fixes a participant would make)."""
    rs = release_state()
    live = rs["live"]
    if n == 0:
        compose("start", SERVICE[live])
        wait_healthy()
    elif n == 1:
        r = subprocess.run(COMPOSE + ["run", "--rm", "--no-deps", "migrate", "python", "-m", "app.db_roles"], capture_output=True, text=True)
        if r.returncode != 0:
            raise SystemExit("db_roles failed:\n" + (r.stdout + r.stderr)[-1500:])
    elif n == 2:
        subprocess.run([sys.executable, "tools/release.py", "rollback"], check=True, capture_output=True)
        bad = "green" if release_state()["live"] == "blue" else "blue"  # the broken copy, now idle: rebuild it right
        compose("up", "-d", "--wait", "--no-deps", "--no-build", "--force-recreate", SERVICE[bad],
                env={f"{bad.upper()}_IMAGE": release_state()["images"][bad]})
    elif n == 3:
        compose("start", "api", "api-green")
        wait_healthy()
    elif n == 4:
        backup.recover(table(), Path(st["backup"]))


def db_container() -> str:
    r = subprocess.run(COMPOSE + ["ps", "-q", "db"], capture_output=True, text=True)
    return r.stdout.strip()


def checks() -> list[tuple[str, bool]]:
    rows = list(csv.DictReader(open(data_file(), encoding="utf-8")))
    expected, first = len(rows), rows[0]
    idcol = list(first)[0]
    out = []
    status, _ = http("/health")
    out.append(("health through the router", status == 200))
    vera = token("vera", "vera-pass-1")
    cleo = token("cleo", "cleo-pass-1")
    out.append(("logins work", bool(vera and cleo)))
    if not (vera and cleo):
        return out
    totals, fails = set(), 0
    for _ in range(20):
        status, body = http(f"/api/v1/{plural()}?limit=1", headers={"Authorization": f"Bearer {vera}"})
        if status == 200:
            totals.add(json.loads(body)["total"])
        else:
            fails += 1
    out.append((f"20 reads through the router, 0 failed (failed: {fails})", fails == 0))
    out.append((f"all {expected} records are there (seen: {sorted(totals) or '-'})", totals == {expected}))
    status, _ = http(f"/api/v1/{plural()}/{first[idcol]}", data=json.dumps({"status": first["status"]}).encode(),
                     headers={"Authorization": f"Bearer {cleo}", "Content-Type": "application/json"}, method="PATCH")
    out.append((f"a change can be saved (PATCH: {status})", status == 200))
    return out


def main() -> int:
    p = argparse.ArgumentParser(description="The timed solo incident")
    p.add_argument("cmd", choices=["start", "verify", "status", "reset"])
    p.add_argument("--who", required=True)
    p.add_argument("--scenario", type=int)
    a = p.parse_args()
    who = slug(a.who)
    if a.cmd == "start":
        if http("/router/status")[0] != 200:
            print("the release stack is not running: uv run python tools/release.py up")
            return 2
        if not all(good for _, good in checks()):
            print("the stack is not healthy before the incident: tools/release.py down, then up, then try again")
            return 2
        n = a.scenario if a.scenario is not None else scenario_for(who)
        Path("backups").mkdir(exist_ok=True)
        dump = backup.backup()
        Path(dump).rename(Path("backups") / f"before-incident-{who}.dump")
        break_it(n)
        now = datetime.now(timezone.utc)
        save(who, {"who": who, "scenario": n, "started": now.isoformat(timespec="seconds"), "resolved": None, "db": db_container(),
                   "backup": str(Path("backups") / f"before-incident-{who}.dump")})
        notes = Path("docs/incidents") / f"{who}-incident.md"
        if not notes.exists() and Path("docs/incidents/TEMPLATE-incident.md").exists():
            notes.write_text(Path("docs/incidents/TEMPLATE-incident.md").read_text().replace("NAME", who).replace("STARTED", now.strftime("%H:%M")))
        print(f"\nINCIDENT started {now:%H:%M} UTC for {who}. The clock is running.")
        print(f"A user reports: \"{REPORTS[n]}\"")
        print(f"Last night's backup: backups/before-incident-{who}.dump. Your notes: {notes}")
        return 0
    st = load(who)
    started = datetime.fromisoformat(st["started"])
    minutes = lambda end: (end - started).total_seconds() / 60
    if a.cmd == "status":
        end = datetime.fromisoformat(st["resolved"]) if st["resolved"] else datetime.now(timezone.utc)
        print(f"{who}: started {started:%H:%M} UTC; {'resolved' if st['resolved'] else 'open'}; {minutes(end):.0f} minutes")
        return 0
    if a.cmd == "reset":
        reset(st["scenario"], st)
        print(f"reset: scenario {st['scenario']} undone")
        return 0
    results = checks()
    if st.get("db") and db_container() != st["db"]:
        results.append(("the same database as at the start (it was recreated: data and evidence lost)", False))
    for name, good in results:
        print(f"  {'ok  ' if good else 'FAIL'} {name}")
    if all(g for _, g in results):
        if not st["resolved"]:
            st["resolved"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            save(who, st)
        print(f"RESOLVED in {minutes(datetime.fromisoformat(st['resolved'])):.0f} minutes. Now finish your notes.")
        return 0
    print("NOT RESOLVED yet")
    return 1


if __name__ == "__main__":
    sys.exit(main())
