# Module 13 | Gate 2 | Integrated delivery
"""Gate 2 · v0.2 pipeline review. Runs every Stage 2 check on the squad's main branch and scores it out of 10.

Run from the repository root, on main, after git pull:   uv run python review_v02.py
It runs the Module 10-12 checkers and the tests, reruns the pipeline on a scratch database
(your db/dev.db, state/ and data/ are not touched) and checks what Git tracks. About a minute.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path.cwd()
TIMEOUT = 300
results = []


def record(points, max_points, label, detail):
    results.append((points, max_points))
    mark = "PASS" if points == max_points else "FAIL"
    print(f"[{mark}] {points:g}/{max_points:g}  {label}: {detail}")


def run(cmd, env=None):
    """Run a command in the repository; return (exit code, combined output)."""
    try:
        done = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=TIMEOUT,
                              env={**os.environ, **(env or {})})
        return done.returncode, done.stdout + done.stderr
    except FileNotFoundError:
        return 127, f"not found: {cmd[0]}"
    except subprocess.TimeoutExpired:
        return 124, f"timed out after {TIMEOUT} s"


def checker(script):
    """Run one self-checker; return (passed, total, first TODO line)."""
    if not (ROOT / script).exists():
        return 0, 7, f"{script} is missing"
    _, out = run([sys.executable, script])
    m = re.search(r"(\d+) of (\d+) checks passed", out)
    first_todo = next((l for l in out.splitlines() if l.startswith("[TODO]")), "")
    return (int(m[1]), int(m[2]), first_todo) if m else (0, 7, out.strip().splitlines()[-1] if out.strip() else "no output")


print(f"Gate 2 · v0.2 pipeline review · {ROOT.name}\n")

# 1. Tests (1 point)
code, out = run([sys.executable, "-m", "pytest", "-q"])
last = out.strip().splitlines()[-1] if out.strip() else "no output"
record(1 if code == 0 else 0, 1, "Tests", last)

# 2. Contract and quality gate (2 points)
p, t, todo = checker("check_contract.py")
code, out = run([sys.executable, "-m", "app.ingest", "--as-of", "2026-12-15T09:00:00"])
gate = "QUALITY GATE: PASS" in out and code == 0
pts = (1 if p == t else 0) + (1 if gate else 0)
record(pts, 2, "Contract and quality gate", f"check_contract {p} of {t}; ingest {'PASS' if gate else 'did not pass'}" + (f"; {todo}" if todo else ""))

# 3. Ingestion (2 points)
p, t, todo = checker("check_ingest.py")
record(2 if p == t else (1 if p >= 5 else 0), 2, "Ingestion", f"check_ingest {p} of {t}" + (f"; {todo}" if todo else ""))

# 4. Pipeline (2 points)
p, t, todo = checker("check_pipeline.py")
record(2 if p == t else (1 if p >= 5 else 0), 2, "Pipeline", f"check_pipeline {p} of {t}" + (f"; {todo}" if todo else ""))

# 5. Reruns on a scratch database (2 points): load, backfill, backfill again with --force, compare.
def reruns():
    sys.path.insert(0, str(ROOT / "src"))
    from sqlalchemy import select
    from app import load as app_load
    from app import pipeline as p
    from app.database import get_engine
    from app.schema import metadata
    landing = ROOT / "data/fixtures/tickets_api.csv"
    if not landing.exists():
        return 0, f"{p.LANDING} is missing: copy it from the Module 12 kit"
    scratch = Path(tempfile.mkdtemp())
    try:
        (scratch / p.LANDING).parent.mkdir(parents=True)
        shutil.copy(landing, scratch / p.LANDING)
        engine = get_engine(f"sqlite:///{scratch}/review.db")
        metadata.create_all(engine)
        app_load.load(engine, str(ROOT / app_load.DATA_FILE))
        os.chdir(scratch)
        quiet = lambda *_: None
        snap = lambda: [tuple(r) for r in engine.connect().execute(select(p.TABLE).order_by(p.TABLE.c[p.ID])).all()]
        before = len(snap())
        first = p.backfill("2026-12-14", "2026-12-16", engine, log=quiet)
        one = snap()
        crash = p.run_pipeline("2026-12-16", engine, force=True, fail_at="load", log=quiet)
        after_crash = snap()
        second = p.backfill("2026-12-14", "2026-12-16", engine, force=True, log=quiet)
        two = snap()
        engine.dispose()
    except Exception as error:  # noqa: BLE001
        return 0, f"{type(error).__name__}: {str(error).splitlines()[0] if str(error) else ''}"
    finally:
        os.chdir(ROOT)
        shutil.rmtree(scratch, ignore_errors=True)
    ok_runs = all(c == 0 for _, c in first + second) and len(first) == 3
    same = one == two and len(one) == before
    safe_crash = crash == 1 and after_crash == one
    pts = (1 if ok_runs and same else 0) + (1 if safe_crash else 0)
    return pts, (f"{before} rows before, {len(one)} after the backfill, {len(two)} after a second backfill "
                 f"({'identical' if one == two else 'DIFFERENT'}); a crash in load "
                 f"{'changed nothing' if safe_crash else 'was not handled safely'}")


pts, detail = reruns()
record(pts, 2, "Reruns", detail)

# 6. Repository hygiene (1 point)
code, tracked = run(["git", "ls-files"])
if code != 0:
    record(0, 1, "Hygiene", "not a Git repository")
else:
    files = tracked.splitlines()
    bad = [f for f in files if f.startswith(("state/", "data/stage/", "data/landing/", "data/quarantine/", "reports/"))
           or f == ".env" or f.endswith((".db", ".sqlite"))]
    # A token written into code: token = "..." (the kit's mock API in tools/ is allowed its test token)
    _, secret = run(["git", "grep", "-l", "-I", "-i", "-E", r"token\s*=\s*['\"][^'\"{}]{6,}['\"]", "--", ".", ":!tools/", ":!*.md"])
    leaks = [f for f in secret.splitlines() if f]
    problems = (["tracked: " + ", ".join(bad[:3]) + (" ..." if len(bad) > 3 else "")] if bad else []) + \
               (["token in: " + ", ".join(leaks[:3])] if leaks else [])
    record(0 if problems else 1, 1, "Hygiene", "; ".join(problems) if problems else
           "no state, landing, stage, reports, databases or tokens tracked by Git")

score = sum(p for p, _ in results)
print(f"\nv0.2 pipeline review: {score:g} of 10 · pass mark 7 · {'PASS' if score >= 7 else 'BELOW THE PASS MARK'}")
sys.exit(0 if score >= 7 else 1)
