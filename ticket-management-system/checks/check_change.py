"""Self-checker for the Module 24 lab: discovery, impact analysis, characterization tests, and a safe change.

Run from the repository root:  export PYTHONPATH=src && uv run python check_change.py
Seven PASS/TODO lines.
"""
import ast
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "tools"))
PKG = ROOT / "src/app/aging"
MAP = ROOT / "docs/discovery/aging-map.md"
IMPACT = ROOT / "docs/discovery/impact-cr24.md"
SPEC = ROOT / "docs/specs/cr24-buckets.md"
TASK = ROOT / "docs/tasks/T7-cr24-buckets.md"
CHAR = ROOT / "tests/characterization/test_aging_golden.py"
GOLDEN = ROOT / "tests/characterization/golden"
ACCEPT = ROOT / "tests/acceptance/test_cr24.py"
FIELDS = ["Goal", "Criteria", "Read first", "Change", "Do not", "Done when", "Estimate", "Depends on"]
passed, total = 0, 7


def ok(msg):
    global passed
    passed += 1
    print(f"[PASS] {msg}")


def todo(msg):
    print(f"[TODO] {msg}")


def read(p: Path) -> str:
    return p.read_text(encoding="utf-8") if p.exists() else ""


def section(text: str, title: str) -> str | None:
    m = re.search(rf"^## {re.escape(title)}[^\n]*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    return m.group(1) if m else None


def bullets(text: str | None) -> list[str]:
    return [b for b in re.findall(r"^(?:-|\d+\.)\s+(.+)$", text or "", re.M) if "TODO" not in b]


def pytest(*args) -> tuple[int, str]:
    run = subprocess.run([sys.executable, "-m", "pytest", *args, "-q", "-p", "no:cacheprovider"],
                         capture_output=True, text=True, cwd=ROOT)
    return run.returncode, (run.stdout.strip().splitlines() or [""])[-1]


def users_of_report() -> set[str]:
    """Files in the package that call into core or read the report's lists by position."""
    found = set()
    for p in PKG.glob("*.py"):
        text = read(p)
        if p.name != "core.py" and (re.search(r"core\.\w+\(", text) or re.search(r'\["(counts|ids|totals)"\]\[\d', text)):
            found.add(p.name)
    return found


print("Checking discovery, impact analysis, characterization tests and the CR-24 change\n")
try:
    from spec_lint import lint
except ImportError:
    lint = None

# 1. Files in place
need = [PKG / "core.py", MAP, IMPACT, SPEC, TASK, CHAR, ACCEPT, ROOT / "tools/map_code.py", ROOT / "tools/spec_lint.py"]
missing = [str(p.relative_to(ROOT)) for p in need if not p.exists()]
if missing or lint is None:
    todo("files in place: copy the kit's starter files; missing: " + ", ".join(missing or ["tools/spec_lint.py"]))
else:
    ok("files in place: the aging package, discovery docs, spec, task, tests, tools")

# 2. Discovery map
dmap = read(MAP)
heads = ["Purpose", "Entry points", "Main flow", "Data in and out", "Surprises", "Open questions"]
lost = [h for h in heads if section(dmap, h) is None]
refs = re.findall(r"src/app/aging/(\w+\.py):(\d+)", dmap)
good = [f"{f}:{n}" for f, n in refs if (PKG / f).exists() and 0 < int(n) <= len(read(PKG / f).splitlines())]
if not dmap:
    todo("discovery map: docs/discovery/aging-map.md not found")
elif lost:
    todo("discovery map: add the section(s) " + ", ".join(lost))
elif "TODO" in dmap:
    todo(f"discovery map: {dmap.count('TODO')} TODO left (Lab A)")
elif len(set(good)) < 3:
    todo(f"discovery map: {len(set(good))} valid file:line references (src/app/aging/<file>.py:<line>); give at least 3")
elif len(bullets(section(dmap, "Surprises"))) < 3:
    todo("discovery map: list at least three surprises")
else:
    ok(f"discovery map: {len(set(good))} checked references, {len(bullets(section(dmap, 'Surprises')))} surprises")

# 3. Impact analysis
imp = read(IMPACT)
before = imp.split("## After the change")[0]
heads = ["Change request", "Touches", "Callers", "Outputs that change", "Risks", "Tests to add first", "After the change"]
lost = [h for h in heads if section(imp, h) is None]
callers = section(imp, "Callers") or ""
missed = [u for u in sorted(users_of_report()) if u not in callers]
if not imp:
    todo("impact analysis: docs/discovery/impact-cr24.md not found")
elif lost:
    todo("impact analysis: add the section(s) " + ", ".join(lost))
elif "TODO" in before:
    todo(f"impact analysis: {before.count('TODO')} TODO left before 'After the change' (Lab B)")
elif missed:
    todo(f"impact analysis: {len(missed)} module(s) that use the report are missing from Callers "
         "(try tools/map_code.py --callers, and search for positional use such as counts[)")
elif len(bullets(section(imp, "Risks"))) < 3:
    todo("impact analysis: list at least three risks")
else:
    ok(f"impact analysis: callers found ({', '.join(sorted(users_of_report()))}), {len(bullets(section(imp, 'Risks')))} risks")

# 4. Characterization tests
names = []
try:
    names = [f.name for f in ast.parse(read(CHAR)).body if isinstance(f, ast.FunctionDef) and f.name.startswith("test_")]
except SyntaxError as err:
    todo(f"characterization tests: syntax error on line {err.lineno}")
goldens = {p.name for p in GOLDEN.glob("*")} if GOLDEN.exists() else set()
if CHAR.exists() and names is not None:
    if not any("csv" in n for n in names) or not any("digest" in n for n in names):
        todo("characterization tests: add test_csv_report and test_digest (Lab B)")
    elif len(names) < 4:
        todo("characterization tests: add a test that pins an odd behaviour (for example the bucket edges)")
    elif not {"report.txt", "report.csv", "digest.txt"} <= goldens:
        todo("characterization tests: record the golden files: UPDATE_GOLDEN=1 uv run pytest tests/characterization")
    else:
        rc, last = pytest("tests/characterization")
        if rc == 0:
            ok(f"characterization tests: {len(names)} tests, golden files match ({last.split(' in ')[0]})")
        else:
            todo(f"characterization tests: {last}. If you changed the code on purpose: read the differences, "
                 "list them under 'After the change', then re-record")

# 5. The change spec and its task
spec = read(SPEC)
acs, bad = lint(spec) if lint and spec else ([], {})
fl = {k.strip(): v.strip() for k, v in re.findall(r"^-\s*([A-Za-z ]+?):\s*(.*)$", read(TASK), re.M)}
refs = {int(n) for n in re.findall(r"AC-(\d+)", fl.get("Criteria", ""))}
changes = [c for c in re.split(r"[,;]", fl.get("Change", "")) if c.strip()]
minutes = re.search(r"(\d+)", fl.get("Estimate", ""))
problem = None
if bad or not acs:
    problem = "the spec's criteria don't pass spec_lint"
elif any(not fl.get(f) for f in FIELDS):
    problem = f"T7 needs '- {next(f for f in FIELDS if not fl.get(f))}: ...'"
elif "TODO" in read(TASK):
    problem = "TODO left in T7"
elif refs != {n for n, _ in acs}:
    problem = "T7's Criteria must name every criterion in the spec (AC-1 ... AC-6)"
elif len(changes) > 3:
    problem = f"T7 changes {len(changes)} files (3 at most)"
elif not minutes or int(minutes.group(1)) > 60:
    problem = "T7: estimate 60 minutes at most"
elif "uv run" not in fl.get("Done when", ""):
    problem = "T7: 'Done when' needs a command"
elif "test" not in fl.get("Do not", "").lower():
    problem = "T7: 'Do not' must protect the tests"
if problem:
    todo("task: " + problem)
else:
    ok(f"task: T7 covers the {len(acs)} criteria; {len(changes)} file(s); tests protected")

# 6. The change works
rc, last = pytest(str(ACCEPT))
if rc == 0:
    ok(f"CR-24: acceptance tests pass ({last.split(' in ')[0]})")
else:
    todo(f"CR-24: acceptance tests say: {last} (Lab C: hand T7 to the agent, or make the change)")

# 7. The change explained, and everything green
after = bullets(section(imp, "After the change"))
csv_golden = read(GOLDEN / "report.csv")
rc_all, last_all = pytest()
if rc != 0:
    todo("after the change: make the change first")
elif "91-120" not in csv_golden:
    todo("after the change: the golden files still show the old buckets: read the differences, then re-record")
elif len(after) < 2:
    todo("after the change: under 'After the change', explain each golden difference (at least two lines)")
elif rc_all != 0:
    todo(f"after the change: the full test suite says: {last_all}")
else:
    ok(f"after the change: differences explained, golden files re-recorded, all tests pass ({last_all.split(' in ')[0]})")

print(f"\n{passed} of {total} checks passed")
