"""Self-checker for the Module 25 capstone: one person, one change request, unfamiliar code.

Run from the repository root:  export PYTHONPATH=src && uv run python check_capstone.py
Seven PASS/TODO lines. The facilitator also runs a separate grader for your CR.
"""
import ast
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "tools"))
PKG = ROOT / "src/app/notices"
CAP = ROOT / "docs/capstone"
BRIEF, NOTES, SPEC, PR, DEMO = (CAP / f for f in ("brief.md", "notes.md", "spec.md", "pr.md", "demo.md"))
ACCEPT = ROOT / "tests/capstone/test_acceptance.py"
GOLDEN_TEST = ROOT / "tests/capstone/test_golden.py"
GOLDEN = ROOT / "tests/capstone/golden"
CRS = {"CR-31", "CR-32", "CR-33", "CR-34"}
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


def fields(text: str) -> dict[str, str]:
    return {k.strip(): v.strip() for k, v in re.findall(r"^-\s*([A-Za-z ]+?):\s*(.*)$", text, re.M)}


def pytest(*args) -> tuple[int, str]:
    run = subprocess.run([sys.executable, "-m", "pytest", *args, "-q", "-p", "no:cacheprovider"],
                         capture_output=True, text=True, cwd=ROOT)
    return run.returncode, (run.stdout.strip().splitlines() or [""])[-1]


print("Checking your capstone: brief, notes, spec, tests, change, pull request record, demo plan\n")
try:
    from spec_lint import lint
except ImportError:
    lint = None

# 1. Brief and files
brief = fields(read(BRIEF))
need = [PKG / "batch.py", BRIEF, NOTES, SPEC, PR, DEMO, ACCEPT, GOLDEN_TEST, ROOT / "tools/spec_lint.py"]
missing = [str(p.relative_to(ROOT)) for p in need if not p.exists()]
cr = brief.get("CR", "").split(" ")[0]
if missing or lint is None:
    todo("brief: copy the kit's starter files; missing: " + ", ".join(missing or ["tools/spec_lint.py"]))
elif any("TODO" in brief.get(k, "TODO") for k in ("Name", "Seat", "Agent used")) or cr not in CRS:
    todo("brief: fill in your name, seat, CR (CR-31 to CR-34) and the agent you will use, in docs/capstone/brief.md")
else:
    ok(f"brief: {brief['Name']}, {cr}, agent: {brief['Agent used']}")

# 2. Discovery and impact notes
notes = read(NOTES)
refs = re.findall(r"src/app/notices/(\w+\.py):(\d+)", notes)
good = {f"{f}:{n}" for f, n in refs if (PKG / f).exists() and 0 < int(n) <= len(read(PKG / f).splitlines())}
lost = [h for h in ("Discovery", "Touches", "Callers", "Risks") if section(notes, h) is None]
if lost:
    todo("notes: add the section(s) " + ", ".join(lost))
elif "TODO" in notes:
    todo(f"notes: {notes.count('TODO')} TODO left (Step 1)")
elif len(good) < 2:
    todo(f"notes: {len(good)} valid file:line reference(s) (src/app/notices/<file>.py:<line>); give at least 2")
elif len(bullets(section(notes, "Risks"))) < 2:
    todo("notes: list at least two risks")
else:
    ok(f"notes: {len(good)} checked references, {len(bullets(section(notes, 'Risks')))} risks")

# 3. Spec
spec = read(SPEC)
acs, bad = lint(spec) if lint and spec else ([], {})
lost = [h for h in ("Purpose", "Acceptance criteria", "Out of scope", "Open questions") if section(spec, h) is None]
if lost:
    todo("spec: add the section(s) " + ", ".join(lost))
elif "TODO" in spec:
    todo(f"spec: {spec.count('TODO')} TODO left (Step 2)")
elif len(acs) < 3:
    todo(f"spec: {len(acs)} criteria; write at least 3")
elif bad:
    n = min(bad)
    todo(f"spec: AC-{n}: {bad[n][0]} (run tools/spec_lint.py docs/capstone/spec.md)")
else:
    ok(f"spec: {len(acs)} testable criteria")

# 4. Tests written, golden files recorded
numbers = {n for n, _ in acs}
names = {}
try:
    for f in ast.parse(read(ACCEPT)).body:
        m = re.match(r"test_ac(\d+)_", getattr(f, "name", ""))
        if isinstance(f, ast.FunctionDef) and m:
            names[int(m.group(1))] = names.get(int(m.group(1)), False) or any(isinstance(x, ast.Assert) or (isinstance(x, ast.Attribute) and x.attr == "raises") for x in ast.walk(f))
except SyntaxError as err:
    names = None
    todo(f"tests: syntax error on line {err.lineno} of tests/capstone/test_acceptance.py")
if names is not None:
    lacking = [n for n in sorted(numbers) if not names.get(n)]
    if not numbers:
        todo("tests: write the spec's criteria first")
    elif lacking:
        todo("tests: write test_ac<n>_... with an assert for AC-" + ", AC-".join(map(str, lacking)) + " (Step 3)")
    elif not {"letters.txt", "summary.txt"} <= ({p.name for p in GOLDEN.glob("*")} if GOLDEN.exists() else set()):
        todo("tests: record the golden files BEFORE changing the code: UPDATE_GOLDEN=1 uv run pytest tests/capstone/test_golden.py")
    else:
        ok(f"tests: {len(names)} acceptance tests for {len(numbers)} criteria; golden files recorded")

# 5. The change works
rc_a, last_a = pytest(str(ACCEPT))
rc_g, last_g = pytest(str(GOLDEN_TEST))
rc_all, last_all = pytest()
if rc_a != 0:
    todo(f"change: your acceptance tests say: {last_a} (Step 4)")
elif rc_g != 0:
    todo(f"change: golden files differ ({last_g}): read each difference, explain it in pr.md, then re-record")
elif rc_all != 0:
    todo(f"change: the full test suite says: {last_all}")
else:
    ok(f"change: acceptance tests pass ({last_a.split(' in ')[0]}); golden files match; all tests pass")

# 6. Pull request record
pr = read(PR)
heads = ["Summary", "Criteria met", "Tests", "Golden differences", "AI use", "Risks and rollback"]
lost = [h for h in heads if section(pr, h) is None]
if lost:
    todo("pull request record: add the section(s) " + ", ".join(lost))
elif "TODO" in pr:
    todo(f"pull request record: {pr.count('TODO')} TODO left (Step 5)")
elif not re.search(r"\d+ passed", section(pr, "Tests") or ""):
    todo("pull request record: under Tests, paste the last line of a test run (\"... passed\")")
elif len(bullets(section(pr, "Criteria met"))) < len(numbers):
    todo(f"pull request record: list each of the {len(numbers)} criteria under Criteria met")
else:
    ok("pull request record: summary, criteria, tests, golden differences, AI use, risks")

# 7. Demo plan
demo = read(DEMO)
minutes = re.search(r"^-\s*Time:\s*(\d+(?:\.\d+)?)", demo, re.M)
lost = [h for h in ("Before", "The change", "Proof") if section(demo, h) is None]
if lost:
    todo("demo plan: add the section(s) " + ", ".join(lost))
elif "TODO" in demo:
    todo(f"demo plan: {demo.count('TODO')} TODO left")
elif not minutes or float(minutes.group(1)) > 3:
    todo("demo plan: '- Time:' must be 3 minutes or less")
else:
    ok(f"demo plan: before, the change, proof, in {minutes.group(1)} minutes")

print(f"\n{passed} of {total} checks passed")
