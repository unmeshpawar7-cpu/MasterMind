"""Self-checker for Module 29: releases, migrations, backups, rollback and model releases.

Run from the repository root:  export PYTHONPATH=src && uv run python check_release.py
Eight PASS/TODO lines: 6 by the end of Day 13, 7 after Day 14, 8 after Day 16.
Lines 5-7 build the image and start the staging stack with a second copy and a router (a few minutes).
Extra docker build flags, if your network needs them:  CHECK_BUILD_FLAGS="--network host" uv run python check_release.py
"""
import csv
import urllib.request
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "src"))
FILES = ["src/app/release_plan.py", "src/app/router.py", "src/app/recovery.py", "src/app/registry.py", "src/app/challenger.py",
         "src/app/risk_model.py", "compose.release.yaml", "tools/release.py", "tools/backup.py", "tools/migration_lint.py",
         "tools/ct_pipeline.py", "docs/release/recovery.md", "docs/release/release-record.md", "docs/release/model-release.md",
         "models/registry.json", "tests/release/test_release_plan.py", "tests/release/test_migration.py",
         "tests/release/test_recovery.py", "tests/release/test_registry.py"]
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


def sh(cmd, timeout=900) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, shell=isinstance(cmd, str), capture_output=True, text=True, cwd=ROOT, timeout=timeout, stdin=subprocess.DEVNULL)


def last(r) -> str:
    lines = (r.stdout + "\n" + r.stderr).strip().splitlines()
    return lines[-1][:150] if lines else "?"


def pytest_line(path: str) -> tuple[bool, str]:
    r = sh(f"{sys.executable} -m pytest -q -p no:cacheprovider -W ignore {path}", timeout=600)
    summary = next((l for l in reversed(r.stdout.splitlines()) if " passed" in l or " failed" in l or "error" in l), last(r))
    return r.returncode == 0, summary.strip("= ")


def served_by() -> str:
    try:
        with urllib.request.urlopen("http://localhost:8080/health", timeout=10) as res:
            return res.headers.get("X-Served-By", "?")
    except Exception:  # noqa: BLE001
        return "?"


def field(doc: str, label: str) -> str:
    m = re.search(rf"^- {re.escape(label)}[^:]*:\s*(.*)$", doc, re.M)
    return m.group(1).strip() if m else ""


print("Checking releases, migrations, backups, rollback and model releases\n")

# 1. Files
missing = [f for f in FILES if not (ROOT / f).exists()]
if missing:
    todo(f"files in place: missing {', '.join(missing[:3])}" + (f" and {len(missing) - 3} more" if len(missing) > 3 else ""))
else:
    ok(f"files in place: {len(FILES)} files")

# 2. Lab A: release decisions
good_a, line = pytest_line("tests/release/test_release_plan.py")
if good_a:
    ok(f"release decisions: {line} (pick, decide, smoke checks)")
else:
    todo(f"release decisions: tests/release/test_release_plan.py: {line} (Lab A, TODO 1-3 in src/app/release_plan.py)")

# 3. Lab B: an expand migration
good_b, line = pytest_line("tests/release/test_migration.py")
if good_b:
    ok(f"migration: {line} (nullable priority column; up, old code, down, up)")
else:
    todo(f"migration: tests/release/test_migration.py: {line} (Lab B, the newest file in migrations/versions)")

# 4. Lab C: checking a restore
good_c, line = pytest_line("tests/release/test_recovery.py")
if good_c:
    ok(f"restore check: {line}")
else:
    todo(f"restore check: tests/release/test_recovery.py: {line} (Lab C, TODO 4 in src/app/recovery.py)")

# 5-7. Live: a release through the router, a backup drill, and two bad releases
REL = [sys.executable, "tools/release.py"]
live = {}
if not shutil.which("docker"):
    reason = "docker not found on this machine"
elif not (good_a and good_b and good_c):
    reason = "finish lines 2-4 first"
else:
    reason = None
    for f in ("deploy/release/state.json", "deploy/release/traffic.json"):
        (ROOT / f).unlink(missing_ok=True)
    if not (ROOT / "secrets/jwt_secret.txt").exists():
        sh(f"{sys.executable} tools/make_secrets.py")
    b = sh(f"docker build {os.environ.get('CHECK_BUILD_FLAGS', '')} -q -t squad-app-api:dev .", timeout=1800)
    try:
        if b.returncode != 0:
            reason = "docker build failed: " + last(b)
        else:
            sh("docker tag squad-app-api:dev squad-app-api:check-good && docker tag squad-app-api:dev squad-app-api:check-bad")
            up = sh(REL + ["up"], timeout=600)
            if up.returncode != 0:
                reason = "tools/release.py up failed: " + last(up)
            else:
                live["good"] = sh(REL + ["release", "--image", "squad-app-api:check-good"], timeout=600)
                live["served"] = served_by()
                live["drill"] = sh([sys.executable, "tools/backup.py", "drill"], timeout=600)
                live["bad1"] = sh(REL + ["release", "--image", "squad-app-api:check-bad", "--break"], timeout=600)
                live["bad2"] = sh(REL + ["release", "--image", "squad-app-api:check-bad", "--break", "--skip-smoke"], timeout=600)
                live["after"] = served_by()
    finally:
        sh(REL + ["down"], timeout=300)
        for f in ("deploy/release/state.json", "deploy/release/traffic.json"):
            (ROOT / f).unlink(missing_ok=True)

if reason:
    todo(f"release through the router: {reason}")
    todo(f"backup drill: {reason}")
else:
    g = live["good"]
    if "PROMOTED" not in g.stdout:
        todo("release through the router: not promoted: " + last(g))
    elif live["served"] != "green":
        todo("release through the router: promoted, but the router did not send traffic to green")
    else:
        ok("release through the router: " + next(l for l in g.stdout.splitlines() if l.startswith("PROMOTED")))
    d = live["drill"]
    doc = read("docs/release/recovery.md")
    if d.returncode != 0:
        todo("backup drill: " + last(d))
    elif "TODO" in doc:
        todo(f"backup drill: the drill passed; {doc.count('TODO')} TODO left in docs/release/recovery.md (Lab C)")
    elif not re.search(r"\d", field(doc, "Measured")):
        todo("backup drill: write the measured seconds in docs/release/recovery.md")
    else:
        ok("backup drill: " + next((l for l in d.stdout.splitlines() if l.startswith("drill:")), "passed") + "; recovery.md written")

# 7. Day 14: the two bad releases, and the release record
doc = read("docs/release/release-record.md")
if reason:
    todo(f"rollback drill: {reason}")
elif "ABORTED" not in live["bad1"].stdout:
    todo("rollback drill: a release with a broken database passed the smoke test (TODO 3)")
elif "ROLLED BACK" not in live["bad2"].stdout:
    todo("rollback drill: a bad release without a smoke test was not rolled back by the canary (TODO 2)")
elif live["after"] != "green":
    todo("rollback drill: after the rollback, the good copy (green) is not serving")
elif "TODO" in doc:
    todo(f"rollback drill: both bad releases stopped; {doc.count('TODO')} TODO left in docs/release/release-record.md (Lab D)")
else:
    ok("rollback drill: smoke stopped bad release 1; canary rolled back bad release 2; release record written")

# 8. Day 16: registry, CT pipeline, champion and challenger
good_e, line = pytest_line("tests/release/test_registry.py")
doc = read("docs/release/model-release.md")
try:
    from app import risk_model as ml
    from app.challenger import decide
    from app.registry import Registry
    reg = Registry(ROOT / "models")
    entries = reg.versions("risk")
    v1 = next(e for e in entries if e["version"] == 1)
    newest = max(entries, key=lambda e: e["version"])
    load = lambda e: json.loads((ROOT / "models" / e["file"]).read_text())
    weeks = {int(p.stem.split("-")[1]): list(csv.DictReader(open(p, encoding="utf-8")))
             for p in sorted((ROOT / "monitoring/weeks").glob("week-*.csv"))}
    labelled = [w for w, rows in sorted(weeks.items()) if rows[0]["label"] != ""]
    new_rows = [r for w, rows in weeks.items() if w not in labelled for r in rows]
    champ, chall = load(v1), load(newest)
    truth = (ml.accuracy(champ, weeks[labelled[-1]]), ml.accuracy(chall, weeks[labelled[-1]]),
             sum(ml.predict(champ, r) == ml.predict(chall, r) for r in new_rows) / len(new_rows))
    verdict = decide(*truth)
except Exception as err:  # noqa: BLE001
    entries, truth, verdict, newest = [], None, None, None
    err_text = str(err)[:100]
if not good_e:
    todo(f"model release: tests/release/test_registry.py: {line} (Lab E, TODO 5 and 6)")
elif truth is None or len(entries) < 2:
    todo("model release: run  uv run python tools/ct_pipeline.py  to train and register a challenger")
elif "TODO" in doc:
    todo(f"model release: {doc.count('TODO')} TODO left in docs/release/model-release.md (Lab E)")
elif f"{truth[0]:.2f}" not in field(doc, "Champion") or f"{truth[1]:.2f}" not in field(doc, "Challenger"):
    todo(f"model release: the accuracies in model-release.md do not match the registry's v1 and v{newest['version']}")
elif verdict not in field(doc, "Decision").lower():
    todo("model release: check the decision against the pipeline's output")
elif verdict == "promote" and newest["stage"] != "production":
    todo("model release: you decided to promote: run  uv run python tools/ct_pipeline.py --promote  (or Registry().promote)")
else:
    ok(f"model release: champion {truth[0]:.2f}, challenger v{newest['version']} {truth[1]:.2f}, agreement {truth[2]:.2f} -> {verdict}")

print(f"\n{passed} of {total} checks passed")
