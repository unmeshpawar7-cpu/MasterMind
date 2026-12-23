"""Self-checker for the Module 22 lab: the spec, its acceptance tests, the agent tasks and AGENTS.md.

Run from the repository root:  export PYTHONPATH=src && uv run python check_spec.py
Seven PASS/TODO lines. Nothing here needs the API: Module 14 builds it.
"""
import ast
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "tools"))
SPEC = ROOT / "docs/api-spec-v1.md"
TESTS = ROOT / "tests/acceptance/test_api_v1.py"
TASKS = ROOT / "docs/tasks"
AGENTS = ROOT / "AGENTS.md"
NEED_TESTS = [1, 2, 3, 4, 8]
SECTIONS = ["Purpose", "Resource", "Endpoints", "Acceptance criteria", "Error shape", "Versioning",
            "Out of scope", "Open questions"]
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


def headings(text: str) -> list[str]:
    return [h.strip() for h in re.findall(r"^## (.+)$", text, re.M)]


def task_files() -> list[Path]:
    return sorted(TASKS.glob("T*.md")) if TASKS.exists() else []


def fields(text: str) -> dict[str, str]:
    found = {}
    for name, value in re.findall(r"^-\s*([A-Za-z ]+?):\s*(.*)$", text, re.M):
        found[name.strip()] = value.strip()
    return found


print("Checking your spec, acceptance tests, tasks and AGENTS.md\n")
try:
    from spec_lint import lint
except ImportError:
    lint = None

# 1. Everything in place
missing = [str(p.relative_to(ROOT)) for p in (SPEC, TESTS, TASKS, AGENTS, ROOT / "tools/spec_lint.py",
                                              ROOT / "tools/pack_task.py") if not p.exists()]
if missing or lint is None:
    todo("files in place: copy the kit's starter files; missing: " + ", ".join(missing or ["tools/spec_lint.py"]))
else:
    ok("files in place: spec, acceptance tests, tasks, AGENTS.md, tools")

spec = read(SPEC)
acs, bad = lint(spec) if lint and spec else ([], {})
numbers = {n for n, _ in acs}

# 2. The spec is complete
heads = [h.split(" (")[0] for h in headings(spec)]
lost = [s for s in SECTIONS if not any(h.startswith(s) for h in heads)]
endpoints = len(re.findall(r"^\|\s*(GET|POST|PUT|PATCH|DELETE) ", spec, re.M))
if not spec:
    todo("spec complete: docs/api-spec-v1.md not found")
elif lost:
    todo("spec complete: add the section(s) " + ", ".join(lost))
elif "TODO" in spec:
    todo(f"spec complete: {spec.count('TODO')} TODO left in docs/api-spec-v1.md (Lab A)")
elif endpoints < 5:
    todo(f"spec complete: the Endpoints table lists {endpoints} endpoints; version 1 has 5")
else:
    ok(f"spec complete: {len(SECTIONS)} sections, {endpoints} endpoints, no TODO")

# 3. The acceptance criteria are testable
if len(acs) < 8:
    todo(f"criteria testable: {len(acs)} numbered criteria; write at least 8 (Lab A)")
elif bad:
    n = min(bad)
    todo(f"criteria testable: AC-{n}: {bad[n][0]} (run tools/spec_lint.py)")
elif numbers != set(range(1, len(acs) + 1)):
    todo("criteria testable: number the criteria 1, 2, 3 ... with no gaps")
else:
    ok(f"criteria testable: {len(acs)} criteria, each with when, then and a value to check")

# 4. Acceptance tests: one per criterion, collected by pytest
names = {}
if TESTS.exists():
    try:
        tree = ast.parse(read(TESTS))
        for f in tree.body:
            m = re.match(r"test_ac(\d+)_", getattr(f, "name", ""))
            if isinstance(f, ast.FunctionDef) and m:
                names[int(m.group(1))] = any(isinstance(x, ast.Assert) for x in ast.walk(f))
    except SyntaxError as err:
        names = None
        todo(f"acceptance tests: syntax error on line {err.lineno}")
if names is not None:
    lacking = [n for n in NEED_TESTS if not names.get(n)]
    orphan = [n for n in names if numbers and n not in numbers]
    if lacking:
        todo("acceptance tests: write test_ac<n>_... with at least one assert for AC-"
             + ", AC-".join(map(str, lacking)) + " (Lab B)")
    elif orphan:
        todo(f"acceptance tests: test_ac{orphan[0]}_... names a criterion the spec doesn't have")
    else:
        run = subprocess.run([sys.executable, "-m", "pytest", str(TESTS), "-q", "-p", "no:cacheprovider"],
                             capture_output=True, text=True, cwd=ROOT)
        last = (run.stdout.strip().splitlines() or [""])[-1]
        if run.returncode not in (0, 5):
            todo(f"acceptance tests: pytest failed: {last}")
        else:
            state = "skipped until the API exists (Module 14)" if "skipped" in last and "passed" not in last else last
            ok(f"acceptance tests: {len(names)} tests for {len(names)} criteria; {state}")

# 5. Tasks: complete
tasks = task_files()
parsed = {t.name: fields(read(t)) for t in tasks}
if len(tasks) < 4:
    todo(f"tasks complete: {len(tasks)} task files in docs/tasks; write at least 4 (Lab B)")
else:
    gaps = [(n, f) for n, fl in parsed.items() for f in FIELDS if not fl.get(f)]
    todos = [t.name for t in tasks if "TODO" in read(t)]
    if gaps:
        todo(f"tasks complete: {gaps[0][0]} needs '- {gaps[0][1]}: ...'")
    elif todos:
        todo(f"tasks complete: TODO left in {todos[0]}")
    else:
        ok(f"tasks complete: {len(tasks)} tasks, every field filled")

# 6. Tasks: traceable and agent-sized
if len(tasks) < 4 or any("TODO" in read(t) for t in tasks):
    todo("tasks traceable and small: finish the task files first")
else:
    problem = None
    covered = set()
    for name, fl in parsed.items():
        refs = {int(n) for n in re.findall(r"AC-(\d+)", fl.get("Criteria", ""))}
        covered |= refs
        changes = [c for c in re.split(r"[,;]", fl.get("Change", "")) if c.strip()]
        minutes = re.search(r"(\d+)", fl.get("Estimate", ""))
        if not refs:
            problem = f"{name}: name the criteria it meets, as AC-<n>"
        elif refs - numbers:
            problem = f"{name}: AC-{min(refs - numbers)} is not in the spec"
        elif len(changes) > 3:
            problem = f"{name}: changes {len(changes)} files; split it (3 at most)"
        elif not minutes or int(minutes.group(1)) > 60:
            problem = f"{name}: estimate in minutes, 60 at most; split bigger tasks"
        elif "uv run" not in fl.get("Done when", ""):
            problem = f"{name}: 'Done when' needs a command to run (uv run ...)"
        if problem:
            break
    if not problem and numbers - covered:
        problem = f"AC-{min(numbers - covered)} is in no task: every criterion needs a task"
    if problem:
        todo("tasks traceable and small: " + problem)
    else:
        ok(f"tasks traceable and small: every criterion in a task; at most 3 files and 60 minutes each")

# 7. AGENTS.md
agents = read(AGENTS)
need = ["Commands", "Layout", "Conventions", "Boundaries", "Done means"]
lost = [s for s in need if s not in headings(agents)]
bound = re.search(r"^## Boundaries\s*$(.*?)(?=^## |\Z)", agents, re.M | re.S)
nevers = len(re.findall(r"^-\s*Never\b", bound.group(1), re.M)) if bound else 0
if not agents:
    todo("AGENTS.md: not found")
elif lost:
    todo("AGENTS.md: add the section(s) " + ", ".join(lost))
elif "TODO" in agents:
    todo("AGENTS.md: TODO left (Lab B, Scribe)")
elif "uv run pytest" not in agents:
    todo("AGENTS.md: the Commands section needs the test command (uv run pytest ...)")
elif nevers < 3:
    todo(f"AGENTS.md: {nevers} 'Never ...' lines in Boundaries; write at least 3")
else:
    ok(f"AGENTS.md: commands, layout, conventions, {nevers} boundaries, done means")

print(f"\n{passed} of {total} checks passed")
