"""Self-checker for Module 28: logs, metrics, traces, alerts, diagnosis and model monitoring.

Run from the repository root:  export PYTHONPATH=src && uv run python check_obs.py
Eight PASS/TODO lines. Check 6 builds the image and starts the staging stack from Module 27 (a few minutes).
Extra docker build flags, if your network needs them:  CHECK_BUILD_FLAGS="--network host" uv run python check_obs.py
"""
import csv
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from bisect import bisect_left
from pathlib import Path

ROOT = Path.cwd()
IMAGE = "squad-app-api:dev"
STAGING = "docker compose -f compose.yaml -f compose.staging.yaml"
PORT = 8001
FILES = ["src/app/observability.py", "src/app/drift.py", "tools/logq.py", "tools/alert_lint.py", "tools/drift_report.py",
         "deploy/observability/alerts.yml", "docs/observability/diagnosis.md", "docs/observability/model-monitoring.md",
         "incidents/incident-13.jsonl", "monitoring/reference.csv", "tests/obs/test_json_logs.py",
         "tests/obs/test_metrics_traces.py", "tests/obs/test_drift.py"]
ANSWER = "df7e70e5021544f4834bbee64a9e3789febc4be81470df629cad6ddb03320a5c"  # sha256 of the cause letter
passed, total = 0, 8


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


def last(r) -> str:
    lines = (r.stdout + "\n" + r.stderr).strip().splitlines()
    return lines[-1][:150] if lines else "?"


def pytest_line(path: str) -> tuple[bool, str]:
    r = sh(f"{sys.executable} -m pytest -q -p no:cacheprovider -W ignore {path}", timeout=300)
    summary = next((l for l in reversed(r.stdout.splitlines()) if " passed" in l or " failed" in l or "error" in l), last(r))
    return r.returncode == 0, summary.strip("= ")


def field(doc: str, label: str) -> str:
    m = re.search(rf"^- {re.escape(label)}[^:]*:\s*(.*)$", doc, re.M)
    return m.group(1).strip() if m else ""


def _psi(ref, cur):  # the checker's own copy, to find the right answers from the data
    vals = sorted(ref)
    edges = sorted({vals[min(len(vals) - 1, int(len(vals) * i / 10))] for i in range(1, 10)})
    def sh_(xs):
        c = [0] * (len(edges) + 1)
        for x in xs:
            c[bisect_left(edges, x)] += 1
        return [max(n / len(xs), 1e-4) for n in c]
    return sum((a - e) * math.log(a / e) for a, e in zip(sh_(cur), sh_(ref)))


print("Checking logs, metrics, traces, alerts, diagnosis and model monitoring\n")

# 1. Files in place, and the libraries added
missing = [f for f in FILES if not (ROOT / f).exists()]
deps = read("pyproject.toml")
if missing:
    todo(f"files in place: missing {', '.join(missing[:3])}" + (f" and {len(missing) - 3} more" if len(missing) > 3 else ""))
elif "prometheus-client" not in deps or "opentelemetry-sdk" not in deps or "pyyaml" not in deps.lower():
    todo("files in place: run  uv add prometheus-client opentelemetry-sdk  and  uv add --dev pyyaml  (Lab A, step 1)")
else:
    ok(f"files in place: {len(FILES)} files; prometheus-client, opentelemetry-sdk and pyyaml added")

# 2. Lab A: JSON logs with request IDs
good, line = pytest_line("tests/obs/test_json_logs.py")
main_py = read("src/app/api/main.py")
if not good:
    todo(f"JSON logs: tests/obs/test_json_logs.py: {line} (Lab A, TODO 1 in src/app/observability.py)")
elif "observability.instrument(app)" not in main_py:
    todo("JSON logs: add observability.instrument(app) before 'return app' in src/app/api/main.py (Lab A)")
else:
    ok(f"JSON logs: {line}; the API is instrumented")

# 3. Lab B: metrics by route, traces linked to logs
good, line = pytest_line("tests/obs/test_metrics_traces.py")
if good:
    ok(f"metrics and traces: {line} (route templates, not IDs; trace ID in every log line)")
else:
    todo(f"metrics and traces: tests/obs/test_metrics_traces.py: {line} (Lab B, TODO 2 and 3)")

# 4. Lab C: alert rules
lint = sh(f"{sys.executable} tools/alert_lint.py deploy/observability/alerts.yml") if (ROOT / "tools/alert_lint.py").exists() else None
if lint is None:
    todo("alerts: tools/alert_lint.py not found")
elif lint.returncode != 0:
    first = next((l.strip("- ").strip() for l in lint.stdout.splitlines() if l.strip().startswith(("-", "FIX  ("))), last(lint))
    todo(f"alerts: {first} (Lab C, deploy/observability/alerts.yml)")
else:
    ok("alerts: " + last(lint) + " (errors and latency, with rates, for:, severity and a runbook)")

# 5. Lab C: diagnosis of incident 13
doc = read("docs/observability/diagnosis.md")
log_lines = [json.loads(l) for l in read("incidents/incident-13.jsonl").splitlines() if l.startswith("{")]
fails = [l for l in log_lines if l.get("status") == 500]
release = next((l for l in log_lines if l.get("msg") == "release started"), None)
cause = field(doc, "Cause").upper()[:1]
evidence = field(doc, "Evidence")
started = re.search(r"\d{1,2}:\d{2}", field(doc, "Started at"))
if not doc or not fails:
    todo("diagnosis: docs/observability/diagnosis.md or the incident log not found")
elif "TODO" in doc:
    todo(f"diagnosis: {doc.count('TODO')} TODO left in docs/observability/diagnosis.md (Lab C)")
elif hashlib.sha256(cause.encode()).hexdigest() != ANSWER:
    todo("diagnosis: not that cause: compare the statuses before and after the release, and read one 500's exc")
elif not any(l["request_id"] in evidence for l in fails):
    todo("diagnosis: the evidence must be the request_id of one failing request (status 500)")
elif not started or not (release["ts"][11:16] <= started.group(0).zfill(5) <= fails[0]["ts"][11:16]):
    todo("diagnosis: when did it start? The first 500 (or the release just before it)")
else:
    ok(f"diagnosis: cause found, with evidence {evidence.split()[0][:16]} and a start time")

# 6. The instrumented API, running in the staging stack
if not shutil.which("docker"):
    todo("staging run: docker not found on this machine")
elif not (ROOT / "compose.staging.yaml").exists():
    todo("staging run: compose.staging.yaml (Module 27) not found")
elif "observability.instrument(app)" not in main_py:
    todo("staging run: instrument the API first (Lab A)")
else:
    data = sorted(ROOT.glob("data/*_db.csv"))
    plural = data[0].name.replace("_db.csv", "") if data else "records"
    first_key = next(iter(csv.DictReader(open(data[0], encoding="utf-8")))) if data else {}
    key = list(first_key.values())[0] if first_key else "X"
    if not (ROOT / "secrets/jwt_secret.txt").exists() and (ROOT / "tools/make_secrets.py").exists():
        sh(f"{sys.executable} tools/make_secrets.py")
    b = sh(f"docker build {os.environ.get('CHECK_BUILD_FLAGS', '')} -q -t {IMAGE} .", timeout=1800)
    up = sh(f"{STAGING} up -d --wait --no-build", timeout=600) if b.returncode == 0 else b
    try:
        if b.returncode != 0:
            todo("staging run: docker build failed: " + last(b))
        elif up.returncode != 0:
            todo("staging run: docker compose up failed: " + last(sh(f"{STAGING} logs --no-color --tail 5 api")))
        else:
            base = f"http://localhost:{PORT}"
            def call(path, data=None, headers=None):
                req = urllib.request.Request(base + path, data=data, headers=headers or {})
                try:
                    with urllib.request.urlopen(req, timeout=10) as res:
                        return res.status, dict(res.headers), res.read().decode()
                except urllib.error.HTTPError as err:
                    return err.code, dict(err.headers), err.read().decode()
            _, _, body = call("/token", urllib.parse.urlencode({"username": "vera", "password": "vera-pass-1"}).encode())
            auth = {"Authorization": "Bearer " + json.loads(body)["access_token"]}
            rid = "check28-" + uuid.uuid4().hex[:8]
            st, hdr, _ = call(f"/api/v1/{plural}?limit=1", headers={**auth, "X-Request-ID": rid})
            call(f"/api/v1/{plural}/{key}", headers=auth)
            call(f"/api/v1/{plural}/NOPE-999", headers=auth)
            _, _, metrics = call("/metrics")
            logs = sh(f"{STAGING} logs --no-color --no-log-prefix api").stdout
            mine = [json.loads(l) for l in logs.splitlines() if l.startswith("{") and rid in l]
            echoed = {k.lower(): v for k, v in hdr.items()}.get("x-request-id")
            if st != 200 or echoed != rid:
                todo(f"staging run: GET /api/v1/{plural} gave {st}; X-Request-ID back: {echoed!r}")
            elif f'route="/api/v1/{plural}/{{key}}"' not in metrics:
                todo("staging run: /metrics has no route template /api/v1/.../{key} (rebuild after Lab B?)")
            elif key in metrics or "NOPE-999" in metrics:
                todo("staging run: an ID appears in /metrics labels: use the route template (TODO 2)")
            elif not mine:
                todo("staging run: no JSON log line with our request ID in docker compose logs api")
            elif not re.fullmatch(r"[0-9a-f]{32}", str(mine[-1].get("trace_id"))):
                todo("staging run: the log line has no trace_id (TODO 3)")
            else:
                ok(f"staging run: :{PORT} answers; X-Request-ID {rid} echoed and logged with trace {mine[-1]['trace_id'][:8]}...; "
                   "/metrics by route template")
    except Exception as err:  # noqa: BLE001
        todo(f"staging run: the API did not answer as expected: {err}")
    finally:
        sh(f"{STAGING} down -v", timeout=300)

# 7. Lab D: PSI and the drift report
good, line = pytest_line("tests/obs/test_drift.py")
rep = sh(f"{sys.executable} tools/drift_report.py") if good else None
if not good:
    todo(f"drift: tests/obs/test_drift.py: {line} (Lab D, TODO 4 and 5 in src/app/drift.py)")
elif rep.returncode != 0:
    todo("drift: tools/drift_report.py fails: " + last(rep))
else:
    ok(f"drift: {line}; drift_report.py prints {len([l for l in rep.stdout.splitlines() if l.strip().startswith('week-')])} weeks")

# 8. Lab E: the model-monitoring decisions
doc = read("docs/observability/model-monitoring.md")
truth = None
try:
    ref = list(csv.DictReader(open(ROOT / "monitoring/reference.csv", encoding="utf-8")))
    feats = [c for c in ref[0] if c not in ("score", "prediction", "label")]
    weeks = {int(p.stem.split("-")[1]): list(csv.DictReader(open(p, encoding="utf-8")))
             for p in sorted((ROOT / "monitoring/weeks").glob("week-*.csv"))}
    def first(col):
        return next((w for w, rows in sorted(weeks.items()) if _psi([float(r[col]) for r in ref], [float(r[col]) for r in rows]) >= 0.25), None)
    drifted = {f: first(f) for f in feats if first(f)}
    truth = (min(drifted, key=drifted.get), drifted[min(drifted, key=drifted.get)], first("score"))
except Exception:  # noqa: BLE001
    pass
if not doc or truth is None:
    todo("model monitoring: docs/observability/model-monitoring.md or the monitoring/ data not found")
elif "TODO" in doc:
    todo(f"model monitoring: {doc.count('TODO')} TODO left in docs/observability/model-monitoring.md (Lab E)")
elif field(doc, "Feature that drifted").strip("`* ") != truth[0]:
    todo("model monitoring: check which feature drifted (the PSI columns of drift_report.py)")
elif re.search(r"\d+", field(doc, "First week")) is None or int(re.search(r"\d+", field(doc, "First week")).group()) != truth[1]:
    todo("model monitoring: check the first week the feature drifted (PSI 0.25 or more)")
elif str(truth[2]) not in field(doc, "Prediction drift"):
    todo("model monitoring: check the first week of prediction drift (the score column)")
elif not re.search(r"label|outcome", field(doc, "Why weeks 5 and 6"), re.I):
    todo("model monitoring: why do weeks 5 and 6 have no accuracy? (look at their label column)")
else:
    ok(f"model monitoring: {truth[0]} drifted from week {truth[1]}; plan and decision written")

print(f"\n{passed} of {total} checks passed")
