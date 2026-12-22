"""Self-checker for Module 26: the image, the Compose stack, and a reproducible, scanned build.

Run from the repository root:  export PYTHONPATH=src && uv run python check_container.py
Seven PASS/TODO lines. Checks 4 and 6 build and start containers (a few minutes the first time).
Extra docker build flags, if your network needs them:  CHECK_BUILD_FLAGS="--network host" uv run python check_container.py
"""
import csv
import json
import os
import re
import shlex
import shutil
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path.cwd()
IMAGE = "squad-app-api:dev"
DOCKERFILE, IGNORE, COMPOSE, SCAN = ROOT / "Dockerfile", ROOT / ".dockerignore", ROOT / "compose.yaml", ROOT / "docs/container/scan.md"
passed, total = 0, 7
docker = shutil.which("docker")


def ok(msg):
    global passed
    passed += 1
    print(f"[PASS] {msg}")


def todo(msg):
    print(f"[TODO] {msg}")


def read(p: Path) -> str:
    return p.read_text(encoding="utf-8") if p.exists() else ""


def sh(cmd: str, timeout: int = 900) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, shell=True, capture_output=True, text=True, cwd=ROOT, timeout=timeout)


def section(text: str, title: str) -> str | None:
    m = re.search(rf"^## {re.escape(title)}[^\n]*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    return m.group(1) if m else None


def norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


print("Checking the Dockerfile, the image, the Compose stack, and the scan record\n")

# 1. Files in place
missing = [p.name for p in (DOCKERFILE, IGNORE, COMPOSE, SCAN) if not p.exists()]
if missing:
    todo("files in place: missing " + ", ".join(missing) + " (Lab A adds .dockerignore)")
else:
    ok("files in place: Dockerfile, .dockerignore, compose.yaml, docs/container/scan.md")

# 2. Dockerfile good practice
df = read(DOCKERFILE)
lines = [l.strip() for l in df.splitlines() if l.strip() and not l.strip().startswith("#")]
froms = [l for l in lines if l.upper().startswith("FROM ")]
args = {m.group(1): m.group(2) for m in re.finditer(r"^ARG\s+(\w+)=(\S+)", df, re.M)}
bases = [re.sub(r"\$\{?(\w+)\}?", lambda m: args.get(m.group(1), m.group(0)), f.split()[1]) for f in froms]
pos = lambda pat: next((i for i, l in enumerate(lines) if re.search(pat, l)), None)
lock_at, src_at = pos(r"^COPY .*uv\.lock"), pos(r"^COPY .*\bsrc\b")
user = [l.split()[1] for l in lines if l.upper().startswith("USER ")]
problems = []
if len(froms) < 2 or not all(re.search(r"\bAS\s+\w+", f, re.I) for f in froms):
    problems.append("use two named stages (FROM ... AS build, FROM ... AS runtime)")
if any(b.endswith(":latest") or ":" not in b for b in bases):
    problems.append("pin the base image to a version tag (never latest)")
if not re.search(r"uv sync[^\n]*--(frozen|locked)", df):
    problems.append("install from the lock: uv sync --frozen")
if lock_at is None or src_at is None or lock_at > src_at:
    problems.append("copy pyproject.toml and uv.lock, and install, BEFORE copying src (layer cache)")
if not user or user[-1] in ("root", "0"):
    problems.append("run as a non-root USER")
if "HEALTHCHECK" not in df:
    problems.append("add a HEALTHCHECK")
cmd = [l for l in lines if l.upper().startswith("CMD ")]
if not cmd or not cmd[-1][3:].strip().startswith("["):
    problems.append('use the exec form for CMD: CMD ["uvicorn", ...]')
if problems:
    todo(f"Dockerfile: {problems[0]} (Lab B)" + (f"; {len(problems) - 1} more" if len(problems) > 1 else ""))
else:
    ok(f"Dockerfile: {len(froms)} stages, pinned base ({bases[-1]}), lock first, non-root, healthcheck")

# 3. .dockerignore
ign = {l.strip().rstrip("/") for l in read(IGNORE).splitlines() if l.strip() and not l.startswith("#")}
need = [n for n in (".env", ".git", ".venv", "__pycache__") if n not in ign]
if not IGNORE.exists():
    todo(".dockerignore: create it (Lab A)")
elif need:
    todo(".dockerignore: also leave out " + ", ".join(need))
else:
    ok(f".dockerignore: {len(ign)} patterns, secrets and local files left out")

# 4. The image builds and is safe to run
built = False
if not docker:
    todo("image: docker not found on this machine")
elif problems:
    todo("image: fix the Dockerfile first")
else:
    flags = os.environ.get("CHECK_BUILD_FLAGS", "")
    b = sh(f"docker build {flags} -q -t {IMAGE} .", timeout=1800)
    if b.returncode != 0:
        todo("image: docker build failed: " + (b.stderr.strip().splitlines() or ["?"])[-1][:150])
    else:
        built = True
        uid = sh(f"docker run --rm --entrypoint id {IMAGE} -u").stdout.strip()
        leaks = sh(f"docker run --rm --entrypoint sh {IMAGE} -c 'ls -a /app'").stdout.split()
        imp = sh(f"docker run --rm --entrypoint python {IMAGE} -c 'import app.api.main'")
        size = sh(f"docker image inspect {IMAGE} --format '{{{{.Size}}}}'").stdout.strip()
        if uid in ("0", ""):
            todo("image: it runs as root (uid 0)")
        elif any(x in leaks for x in (".env", ".git", "tests")):
            todo("image: /app contains " + ", ".join(x for x in (".env", ".git", "tests") if x in leaks))
        elif imp.returncode != 0:
            todo("image: python -c 'import app.api.main' fails inside it: " + imp.stderr.strip().splitlines()[-1][:120])
        else:
            mb = int(size) / 1e6 if size.isdigit() else 0
            ok(f"image: builds; runs as uid {uid}; no .env or .git inside; {mb:,.0f} MB")

# 5. compose.yaml, read without running it
cfg = None
if docker and COMPOSE.exists():
    r = sh("docker compose config --format json --no-interpolate")
    cfg = json.loads(r.stdout) if r.returncode == 0 else None
services = (cfg or {}).get("services", {})
raw = read(COMPOSE)
problem = None
if not COMPOSE.exists():
    problem = "compose.yaml not found"
elif cfg is None:
    problem = "docker compose config fails: " + (r.stderr.strip().splitlines() or ["docker not found"])[-1][:150] if docker else "docker not found"
elif not {"db", "migrate", "api"} <= set(services):
    problem = "services db, migrate and api (Lab C)"
elif "healthcheck" not in services["db"]:
    problem = "db needs a healthcheck"
elif services["api"].get("depends_on", {}).get("migrate", {}).get("condition") != "service_completed_successfully":
    problem = "api must wait for migrate: condition service_completed_successfully"
elif services["migrate"].get("depends_on", {}).get("db", {}).get("condition") != "service_healthy":
    problem = "migrate must wait for db: condition service_healthy"
elif re.search(r"^\s*\w*(PASSWORD|SECRET)\w*\s*:\s*(?!['\"]?\$\{)\S", raw, re.M) or re.search(r"://\w+:(?!\$\{)[^@\s]+@", raw):
    problem = "a password or secret is written in compose.yaml: use ${...} from .env"
elif not (cfg.get("volumes") or {}):
    problem = "keep the database in a named volume"
if problem:
    todo("compose.yaml: " + problem)
else:
    ok("compose.yaml: db (healthy) → migrate (completed) → api; secrets from .env; named volume")

# 6. The stack runs
if problem or not built:
    todo("stack: fix compose.yaml and the image first")
else:
    data = sorted(ROOT.glob("data/*_db.csv"))
    plural = data[0].name.replace("_db.csv", "") if data else "records"
    rows = sum(1 for _ in csv.DictReader(open(data[0], encoding="utf-8"))) if data else 0
    up = sh("docker compose up -d --wait --no-build", timeout=600)
    try:
        if up.returncode != 0:
            todo("stack: docker compose up failed: " + (up.stderr.strip().splitlines() or ["?"])[-1][:150])
        else:
            def get(url, data=None, headers=None):
                req = urllib.request.Request(url, data=data, headers=headers or {})
                with urllib.request.urlopen(req, timeout=10) as res:
                    return res.status, json.loads(res.read())
            st, _ = get("http://localhost:8000/health")
            _, tok = get("http://localhost:8000/token", urllib.parse.urlencode({"username": "vera", "password": "vera-pass-1"}).encode())
            _, page = get(f"http://localhost:8000/api/v1/{plural}?limit=1", headers={"Authorization": "Bearer " + tok["access_token"]})
            if st == 200 and page.get("total") == rows:
                ok(f"stack: health 200; vera logged in; {page['total']} {plural} from PostgreSQL")
            else:
                todo(f"stack: expected {rows} {plural}, got {page.get('total')}")
    except Exception as err:  # noqa: BLE001
        todo(f"stack: the API did not answer as expected: {err}")
    finally:
        sh("docker compose down -v", timeout=300)

# 7. Reproducible and scanned
scan = read(SCAN)
lock = sh("uv lock --check")
problem = None
if lock.returncode != 0:
    problem = "uv.lock is out of date with pyproject.toml: run uv lock and commit it"
elif not built:
    problem = "build the image first"
else:
    exp = sh("uv export --frozen --no-dev --no-hashes --no-emit-project --format requirements-txt").stdout
    # Compare inside the image, so environment markers (python version, platform) are judged where the code runs
    code = (
        "import sys, re, json, importlib.metadata as m\n"
        "from packaging.markers import Marker\n"
        "n = lambda s: re.sub(r'[-_.]+', '-', s).lower()\n"
        "want = set()\n"
        "for line in sys.stdin.read().splitlines():\n"
        "    mt = re.match(r'^([A-Za-z0-9_.\\-]+)==([^\\s;]+)\\s*(?:;\\s*(.+))?$', line.strip())\n"
        "    if mt and (not mt.group(3) or Marker(mt.group(3)).evaluate()):\n"
        "        want.add(n(mt.group(1)) + '==' + mt.group(2))\n"
        "got = {n(d.metadata['Name']) + '==' + d.version for d in m.distributions()} - {x for x in []}\n"
        "got = {g for g in got if not g.startswith('squad-app==')}\n"
        "print(json.dumps({'want': len(want), 'missing': sorted(want - got), 'extra': sorted(got - want)}))\n"
    )
    run = subprocess.run(["docker", "run", "--rm", "-i", "--entrypoint", "python", IMAGE, "-c", code],
                         input=exp, capture_output=True, text=True, cwd=ROOT)
    res = json.loads(run.stdout) if run.returncode == 0 and run.stdout.strip() else None
    want = res["want"] if res else 0
    if res is None:
        problem = "could not list the image's packages: " + (run.stderr.strip().splitlines() or ["?"])[-1][:120]
    elif res["missing"] or res["extra"]:
        diff = (res["missing"] + res["extra"])[:3]
        problem = f"the image's packages differ from uv.lock: {', '.join(diff)}"
    elif any(section(scan, h) is None for h in ("Tools", "Findings", "Decision", "Reproducible")):
        problem = "docs/container/scan.md needs Tools, Findings, Decision and Reproducible sections"
    elif "TODO" in scan:
        problem = f"{scan.count('TODO')} TODO left in docs/container/scan.md (Lab D)"
if problem:
    todo("reproducible and scanned: " + problem)
else:
    ok(f"reproducible and scanned: lock up to date; the image holds exactly the lock's {want} packages; scan recorded")

print(f"\n{passed} of {total} checks passed")
