"""Self-checker for the Module 23 lab: a spec'd feature built by an agent, reviewed, and the spec refined.

Run from the repository root:  export PYTHONPATH=src && uv run python check_summary.py
Seven PASS/TODO lines.
"""
import ast
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "tools"))
SPEC = ROOT / "docs/specs/summary.md"
TESTS = ROOT / "tests/acceptance/test_summary.py"
CONFTEST = ROOT / "tests/acceptance/conftest.py"
TASKS = [ROOT / "docs/tasks/T5-summary.md", ROOT / "docs/tasks/T6-summary-totals.md"]
REVIEW = ROOT / "docs/reviews/T5-review.md"
RUBRIC = ROOT / "docs/spec-rubric.md"
CODE = ROOT / "src/app/api/summary.py"
SECTIONS = ["Purpose", "Endpoint", "Response", "Acceptance criteria", "Out of scope", "Open questions",
            "Changes after review"]
FIELDS = ["Goal", "Criteria", "Read first", "Change", "Do not", "Done when", "Estimate", "Depends on"]
SCORES = ["Testable", "Complete", "Bounded", "Traceable", "Unambiguous"]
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


def fields(text: str) -> dict[str, str]:
    return {k.strip(): v.strip() for k, v in re.findall(r"^-\s*([A-Za-z0-9 ]+?):\s*(.*)$", text, re.M)}


def pytest(*args) -> tuple[int, str]:
    run = subprocess.run([sys.executable, "-m", "pytest", str(TESTS), "-q", "-p", "no:cacheprovider", *args],
                         capture_output=True, text=True, cwd=ROOT)
    return run.returncode, (run.stdout.strip().splitlines() or [""])[-1]


print("Checking the summary feature: spec, tests, tasks, code, review, rubric\n")
try:
    from spec_lint import lint
except ImportError:
    lint = None

# 1. Files in place
need = [SPEC, TESTS, CONFTEST, *TASKS, REVIEW, RUBRIC, ROOT / "tools/spec_lint.py", ROOT / "tools/pack_task.py"]
missing = [str(p.relative_to(ROOT)) for p in need if not p.exists()]
if missing or lint is None:
    todo("files in place: copy the kit's starter files; missing: " + ", ".join(missing or ["tools/spec_lint.py"]))
else:
    ok("files in place: spec, tests, tasks, review, rubric, tools")

spec = read(SPEC)
acs, bad = lint(spec) if lint and spec else ([], {})
numbers = {n for n, _ in acs}
before_review = spec.split("## Changes after review")[0]

# 2. Spec complete and testable
lost = [s for s in SECTIONS if section(spec, s) is None]
fields_rows = len(re.findall(r"^\|\s*`[^`]+`\s*\|", section(spec, "Response") or "", re.M))
if not spec:
    todo("spec: docs/specs/summary.md not found")
elif lost:
    todo("spec: add the section(s) " + ", ".join(lost))
elif "TODO" in before_review:
    todo(f"spec: {before_review.count('TODO')} TODO left before 'Changes after review' (Lab A)")
elif fields_rows < 4:
    todo(f"spec: the Response table lists {fields_rows} fields in `backticks`; the summary has 4")
elif len(acs) < 6:
    todo(f"spec: {len(acs)} criteria; write at least 6")
elif bad:
    n = min(bad)
    todo(f"spec: AC-{n}: {bad[n][0]} (run tools/spec_lint.py docs/specs/summary.md)")
else:
    ok(f"spec: {len(acs)} testable criteria, {fields_rows} response fields, scope and questions written")

# 3. Acceptance tests: one per criterion
names = {}
tree = None
try:
    tree = ast.parse(read(TESTS)) if TESTS.exists() else None
except SyntaxError as err:
    todo(f"acceptance tests: syntax error on line {err.lineno}")
if tree is not None:
    for f in tree.body:
        m = re.match(r"test_summary_ac(\d+)_", getattr(f, "name", ""))
        if isinstance(f, ast.FunctionDef) and m:
            names[int(m.group(1))] = names.get(int(m.group(1)), False) or any(isinstance(x, ast.Assert) for x in ast.walk(f))
    lacking = [n for n in sorted(numbers) if not names.get(n)]
    orphan = [n for n in names if n not in numbers]
    rc, last = pytest("--collect-only")
    if not numbers:
        todo("acceptance tests: write the criteria first")
    elif lacking:
        todo("acceptance tests: write test_summary_ac<n>_... with an assert for AC-" + ", AC-".join(map(str, lacking)))
    elif orphan:
        todo(f"acceptance tests: test_summary_ac{orphan[0]}_... names a criterion the spec doesn't have")
    elif rc not in (0, 5):
        todo(f"acceptance tests: pytest cannot collect them: {last}")
    else:
        ok(f"acceptance tests: a test for each of the {len(numbers)} criteria")

# 4. Tasks
parsed = {t.name: fields(read(t)) for t in TASKS if t.exists()}
problem = None
covered = set()
if len(parsed) < 2:
    problem = "write docs/tasks/T5-summary.md and T6-summary-totals.md"
for name, fl in parsed.items():
    if problem:
        break
    gap = next((f for f in FIELDS if not fl.get(f)), None)
    refs = {int(n) for n in re.findall(r"AC-(\d+)", fl.get("Criteria", ""))}
    covered |= refs
    changes = [c for c in re.split(r"[,;]", fl.get("Change", "")) if c.strip()]
    minutes = re.search(r"(\d+)", fl.get("Estimate", ""))
    if gap:
        problem = f"{name} needs '- {gap}: ...'"
    elif "TODO" in read(ROOT / "docs/tasks" / name):
        problem = f"TODO left in {name}"
    elif not refs or refs - numbers:
        problem = f"{name}: name criteria from the spec as AC-<n>"
    elif len(changes) > 3:
        problem = f"{name}: changes {len(changes)} files (3 at most)"
    elif not minutes or int(minutes.group(1)) > 60:
        problem = f"{name}: estimate 60 minutes at most"
    elif "uv run" not in fl.get("Done when", ""):
        problem = f"{name}: 'Done when' needs a command (uv run ...)"
if not problem and numbers - covered:
    problem = f"AC-{min(numbers - covered)} is in no task"
if problem:
    todo("tasks: " + problem)
else:
    ok("tasks: T5 and T6 cover every criterion; small, with a command each")

# 5. The feature works
if not CODE.exists():
    todo("feature: src/app/api/summary.py not there yet: hand T5 and T6 to the agent (Lab B), or build them")
elif not names:
    todo("feature: no acceptance tests to run")
else:
    rc, last = pytest()
    if rc == 0 and "skipped" not in last:
        ok(f"feature: all summary acceptance tests pass ({last.split(' in ')[0]})")
    else:
        todo(f"feature: the acceptance tests say: {last}")

# 6. Review recorded
review = read(REVIEW)
rf = fields(review)
boxes = re.findall(r"^- \[( |x|X)\]", review, re.M)
findings = [v for k, v in rf.items() if re.fullmatch(r"F\d+", k) and "TODO" not in v and v]
decision = rf.get("Decision", "")
if not review:
    todo("review: docs/reviews/T5-review.md not found")
elif any("TODO" in rf.get(k, "TODO") for k in ("Pull request", "Written by", "Reviewed by")):
    todo("review: fill in the pull request, who wrote it and who reviewed it")
elif len(boxes) < 5 or any(b == " " for b in boxes):
    todo(f"review: {sum(b == ' ' for b in boxes)} checklist box(es) not ticked [x]")
elif not findings:
    todo("review: write at least one finding (F1: ...)")
elif not re.match(r"(Approve|Request changes)", decision):
    todo("review: Decision must start with 'Approve' or 'Request changes'")
else:
    ok(f"review: 5 checks, {len(findings)} finding(s), decision: {decision.split(' (')[0]}")

# 7. Spec refined and scored
changes = section(spec, "Changes after review") or ""
bullets = [b for b in re.findall(r"^-\s+(.+)$", changes, re.M) if "TODO" not in b]
rub = fields(read(RUBRIC))
vals = {k: rub.get(k, "") for k in SCORES}
if not bullets or "TODO" in changes:
    todo("spec refined: write at least one line under 'Changes after review' (Lab C)")
elif not RUBRIC.exists() or any(not re.fullmatch(r"[012]", v) for v in vals.values()):
    todo("rubric: score each line of docs/spec-rubric.md 0, 1 or 2")
elif "TODO" in rub.get("Scored by", "TODO") + rub.get("Spec of", "TODO"):
    todo("rubric: say who scored it and whose spec it is")
elif rub.get("Total", "") != str(sum(int(v) for v in vals.values())):
    todo(f"rubric: Total should be {sum(int(v) for v in vals.values())}")
else:
    ok(f"spec refined ({len(bullets)} change(s)) and scored: {rub['Total']} of 10")

print(f"\n{passed} of {total} checks passed")
