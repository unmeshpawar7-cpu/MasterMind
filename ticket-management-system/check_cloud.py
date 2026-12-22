"""Self-checker for Module 27: environments, secrets, least privilege and a private network.

Run from the repository root:  export PYTHONPATH=src && uv run python check_cloud.py
Seven PASS/TODO lines. Check 6 builds the image and starts the staging stack (a few minutes the first time).
Extra docker build flags, if your network needs them:  CHECK_BUILD_FLAGS="--network host" uv run python check_cloud.py
"""
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path.cwd()
IMAGE = "squad-app-api:dev"
STAGING = "docker compose -f compose.yaml -f compose.staging.yaml"
PORT = 8001
FILES = ["src/app/settings.py", "src/app/db_roles.py", "compose.staging.yaml", "tools/make_secrets.py",
         "tools/iam_lint.py", "deploy/iam/api-runtime-policy.json", "docs/cloud/environments.md",
         "tests/cloud/test_settings.py", "tests/cloud/test_secrets.py"]
passed, total = 0, 7
docker = shutil.which("docker")


def ok(msg):
    global passed
    passed += 1
    print(f"[PASS] {msg}")


def todo(msg):
    print(f"[TODO] {msg}")


def read(p) -> str:
    p = ROOT / p
    return p.read_text(encoding="utf-8") if p.exists() else ""


def sh(cmd: str, timeout: int = 900) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, shell=True, capture_output=True, text=True, cwd=ROOT, timeout=timeout)


def last(r: subprocess.CompletedProcess) -> str:
    lines = (r.stdout + "\n" + r.stderr).strip().splitlines()
    return lines[-1][:150] if lines else "?"


def pytest_line(path: str) -> tuple[bool, str]:
    r = sh(f"{sys.executable} -m pytest -q -p no:cacheprovider {path}", timeout=300)
    summary = next((l for l in reversed(r.stdout.splitlines()) if " passed" in l or " failed" in l or "error" in l), last(r))
    return r.returncode == 0, summary.strip("= ")


print("Checking environments, secrets, least privilege and the staging network\n")

# 1. Files in place
missing = [f for f in FILES if not (ROOT / f).exists()]
if missing:
    todo(f"files in place: missing {', '.join(missing[:3])}" + (f" and {len(missing) - 3} more" if len(missing) > 3 else ""))
else:
    ok(f"files in place: {len(FILES)} files (settings, db_roles, staging compose, IAM policy, environments doc, tests)")

# 2. Lab A: settings per environment
good, line = pytest_line("tests/cloud/test_settings.py")
if good:
    ok(f"settings: {line} (dev works with nothing set; staging and prod refuse unsafe values)")
else:
    todo(f"settings: tests/cloud/test_settings.py: {line} (Lab A, TODO 1 in src/app/settings.py)")

# 3. Lab B: secrets from files, and never committed
good, line = pytest_line("tests/cloud/test_secrets.py")
ignored = {l.strip().rstrip("/*") for l in read(".gitignore").splitlines()}
if not good:
    todo(f"secrets: tests/cloud/test_secrets.py: {line} (Lab B, TODO 2 and wiring security.py and database.py)")
elif "secrets" not in ignored:
    todo("secrets: add secrets/ to .gitignore, so the files never reach Git")
else:
    ok(f"secrets: {line}; secrets/ is in .gitignore")

# 4. Lab C: an IAM policy with least privilege
lint = sh(f"{sys.executable} tools/iam_lint.py deploy/iam/api-runtime-policy.json") if (ROOT / "tools/iam_lint.py").exists() else None
if lint is None:
    todo("IAM policy: tools/iam_lint.py not found")
elif lint.returncode != 0:
    first = next((l.strip("- ").strip() for l in lint.stdout.splitlines() if l.strip().startswith("-")), last(lint))
    todo(f"IAM policy: {first} (Lab C, deploy/iam/api-runtime-policy.json)")
else:
    ok("IAM policy: " + last(lint) + " (named actions, named resources, no iam:)")

# 5. Lab C: the staging stack, read without running it
cfg, problem = None, None
if not docker:
    problem = "docker not found on this machine"
elif not (ROOT / "compose.staging.yaml").exists():
    problem = "compose.staging.yaml not found"
else:
    r = sh(f"{STAGING} config --format json --no-interpolate")
    cfg = json.loads(r.stdout) if r.returncode == 0 else None
    if cfg is None:
        problem = "docker compose config fails: " + last(r)
if cfg:
    svc = cfg.get("services", {})
    nets = cfg.get("networks", {})
    secret_names = lambda s: {x if isinstance(x, str) else x.get("source") for x in svc.get(s, {}).get("secrets", [])}
    def env(s):
        e = svc.get(s, {}).get("environment") or {}
        return dict(x.split("=", 1) if "=" in x else (x, None) for x in e) if isinstance(e, list) else e
    on = lambda s: set(svc.get(s, {}).get("networks") or {})
    raw = read("compose.staging.yaml")
    if not {"db", "migrate", "api"} <= set(svc):
        problem = "services db, migrate and api"
    elif not nets.get("backend", {}).get("internal"):
        problem = "the backend network must be internal: true"
    elif on("db") != {"backend"} or svc["db"].get("ports"):
        problem = "db: only on the backend network, and no published port"
    elif on("migrate") != {"backend"}:
        problem = "migrate: only on the backend network"
    elif on("api") != {"frontend", "backend"}:
        problem = "api: on the frontend and backend networks (TODO in compose.staging.yaml)"
    elif env("api").get("DATABASE_URL") or env("api").get("JWT_SECRET") or env("migrate").get("DATABASE_URL"):
        problem = "no DATABASE_URL or JWT_SECRET values in staging: !reset null, and use secrets"
    elif env("api").get("APP_ENV") != "staging" or env("migrate").get("APP_ENV") != "staging":
        problem = "APP_ENV: staging for api and migrate"
    elif env("api").get("DB_USER") in (None, "app", "postgres"):
        problem = "api must log in as its own limited user (DB_USER: app_rw), not the owner"
    elif "db_owner_password" in secret_names("api"):
        problem = "api must not get the owner's password (db_owner_password)"
    elif not {"jwt_secret", "app_db_password"} <= secret_names("api"):
        problem = "api needs the secrets jwt_secret and app_db_password"
    elif "app.db_roles" not in json.dumps(svc["migrate"].get("command")):
        problem = "migrate must run python -m app.db_roles after the load"
    elif "app.settings" not in json.dumps(svc["api"].get("command")):
        problem = "api must check its settings first: python -m app.settings && exec uvicorn ..."
    elif re.search(r"^\s*\w*(PASSWORD|SECRET)\w*\s*:\s*(?!(!reset|null|/run/secrets/|['\"]?\$\{))\S", raw, re.M):
        problem = "a password or secret value is written in compose.staging.yaml"
if problem:
    todo("staging stack: " + problem + " (Lab C)")
else:
    ok("staging stack: db and migrate on an internal network; api on both; secrets as files; api logs in as its own user")

# 6. The staging stack runs, and least privilege holds
if problem:
    todo("staging run: fix compose.staging.yaml first")
elif re.search(r"^GRANTS[^=\n]*=\s*\[\s*\]", read("src/app/db_roles.py"), re.M):
    todo("staging run: GRANTS in src/app/db_roles.py is empty (Lab C, TODO 3)")
else:
    data = sorted(ROOT.glob("data/*_db.csv"))
    plural = data[0].name.replace("_db.csv", "") if data else "records"
    rows = sum(1 for _ in csv.DictReader(open(data[0], encoding="utf-8"))) if data else 0
    if not (ROOT / "secrets/jwt_secret.txt").exists():
        sh(f"{sys.executable} tools/make_secrets.py")
    flags = os.environ.get("CHECK_BUILD_FLAGS", "")
    b = sh(f"docker build {flags} -q -t {IMAGE} .", timeout=1800)
    up = sh(f"{STAGING} up -d --wait --no-build", timeout=600) if b.returncode == 0 else b
    try:
        if b.returncode != 0:
            todo("staging run: docker build failed: " + last(b))
        elif up.returncode != 0:
            logs = sh(f"{STAGING} logs --no-color --tail 5 migrate api")
            todo("staging run: docker compose up failed: " + last(logs))
        else:
            def get(url, data=None, headers=None):
                req = urllib.request.Request(url, data=data, headers=headers or {})
                with urllib.request.urlopen(req, timeout=10) as res:
                    return res.status, json.loads(res.read())
            base = f"http://localhost:{PORT}"
            st, _ = get(base + "/health")
            _, tok = get(base + "/token", urllib.parse.urlencode({"username": "vera", "password": "vera-pass-1"}).encode())
            _, page = get(f"{base}/api/v1/{plural}?limit=1", headers={"Authorization": "Bearer " + tok["access_token"]})
            probe = (
                "from sqlalchemy import text\n"
                "from app.database import get_engine\n"
                "e = get_engine()\n"
                "for sql in ('DROP TABLE " + plural + "', 'DELETE FROM " + plural + "'):\n"
                "    try:\n"
                "        with e.begin() as c:\n"
                "            c.execute(text(sql))\n"
                "        print('ALLOWED', sql)\n"
                "    except Exception as err:\n"
                "        print('DENIED', sql, type(getattr(err, 'orig', err)).__name__)\n"
                "with e.connect() as c:\n"
                "    print('USER', c.execute(text('select current_user')).scalar())\n"
            )
            pr = subprocess.run(STAGING.split() + ["exec", "-T", "api", "python", "-"], input=probe,
                                capture_output=True, text=True, cwd=ROOT, timeout=120)
            published = sh(f"{STAGING} port db 5432").stdout.strip()  # ":0" or empty means not published
            published = published if re.search(r":[1-9]\d*$", published) else ""
            user = re.search(r"USER (\S+)", pr.stdout)
            if st != 200 or page.get("total") != rows:
                todo(f"staging run: expected {rows} {plural} on port {PORT}, got {page.get('total')}")
            elif not user:
                todo("staging run: could not probe the database from the api: " + last(pr))
            elif "ALLOWED" in pr.stdout:
                can = re.search(r"ALLOWED (\w+)", pr.stdout).group(1)
                todo(f"staging run: the api's login ({user.group(1)}) can {can}: grant less in GRANTS (src/app/db_roles.py)")
            elif published:
                todo(f"staging run: the database is published on {published}: remove its ports")
            else:
                ok(f"staging run: health 200 on :{PORT}; {page['total']} {plural}; api is {user.group(1)}, "
                   "DROP and DELETE refused; db not reachable from the host")
    except Exception as err:  # noqa: BLE001
        todo(f"staging run: the API did not answer as expected: {err}")
    finally:
        sh(f"{STAGING} down -v", timeout=300)

# 7. Lab D: the environments document
doc = read("docs/cloud/environments.md")
rows_env = [l for l in doc.splitlines() if re.match(r"^\|\s*(dev|staging|prod)\s*\|", l)]
rows_map = [l for l in doc.splitlines() if l.startswith("|") and "---" not in l]
if not doc:
    todo("environments doc: docs/cloud/environments.md not found")
elif "TODO" in doc:
    todo(f"environments doc: {doc.count('TODO')} TODO left in docs/cloud/environments.md (Lab D)")
elif len(rows_env) < 3:
    todo("environments doc: one row each for dev, staging and prod")
elif "App Runner" in doc and "not" not in doc.split("App Runner")[1][:120]:
    todo("environments doc: AWS App Runner takes no new customers after 30 April 2026: choose another service")
else:
    ok(f"environments doc: 3 environments, {len(rows_map) - 2 - 3} cloud mappings, promotion and cost notes")

print(f"\n{passed} of {total} checks passed")
