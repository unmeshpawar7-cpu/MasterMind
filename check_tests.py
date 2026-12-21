# Module 5 | Day 2 | Automated tests
"""Self-checker for the Module 5 Day 2 lab: the test safety net.

Run from the repository root:  uv run python check_tests.py
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path.cwd()
passed = 0
total = 7


def ok(msg):
    global passed
    passed += 1
    print(f"[PASS] {msg}")


def todo(msg):
    print(f"[TODO] {msg}")


def run_pytest(extra_env=None):
    """Run the whole suite; return {test id: outcome} and pytest's exit code."""
    report = Path(tempfile.mkdtemp()) / "report.xml"
    env = dict(os.environ, **(extra_env or {}))
    proc = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                           f"--junitxml={report}", "tests"], cwd=ROOT, env=env,
                          capture_output=True, text=True)
    results = {}
    if report.exists():
        for case in ET.parse(report).getroot().iter("testcase"):
            outcome = "passed"
            for child in case:
                if child.tag in ("failure", "error"):
                    outcome = "failed"
                elif child.tag == "skipped":
                    outcome = "skipped"
            results[case.get("name")] = outcome
    return results, proc.returncode


def outcome(results, name):
    return results.get(name, "missing")


print("Checking your test safety net\n")

# 1 - pytest is installed and finds the tests
if not (ROOT / "tests").is_dir() or not (ROOT / "src" / "app").is_dir():
    print("Run this from the repository root (the folder with src/ and tests/).")
    sys.exit(1)
results, code = run_pytest()
if len(results) >= 10:
    ok(f"pytest runs and finds {len(results)} tests")
else:
    todo("Step 1: copy the tests/ folder in and run uv sync (pytest must be a dev dependency)")

# 2 - the records fixture
if outcome(results, "test_records_fixture") == "passed":
    ok("The records fixture gives 5 records")
else:
    todo("TODO 2: write the records fixture in tests/conftest.py")

# 3 - three summary tests
names = ["test_count_by_status", "test_needs_attention", "test_total_value"]
if all(outcome(results, n) == "passed" for n in names):
    ok("count_by_status, needs_attention and total_value are tested")
else:
    left = [n for n in names if outcome(results, n) != "passed"]
    todo("TODO 3: finish " + ", ".join(left))

# 4 - parametrised bad rows
cases = {k: v for k, v in results.items() if k.startswith("test_bad_row_is_rejected[")}
if len(cases) >= 4 and all(v == "passed" for v in cases.values()):
    ok(f"One parametrised test checks {len(cases)} bad rows")
else:
    todo(f"TODO 4: test_bad_row_is_rejected has {len(cases)} case(s); it needs 4, all passing")

# 5 - loader tests
names = ["test_read_rows_rejects_other_suffix", "test_write_summary_round_trip"]
if all(outcome(results, n) == "passed" for n in names):
    ok("read_rows and write_summary are tested with tmp_path")
else:
    left = [n for n in names if outcome(results, n) != "passed"]
    todo("TODO 5: finish " + ", ".join(left))

# 6 - do the tests catch real bugs? Plant three bugs in a copy of the code.
BUGS = [
    ("models.py", r"if r\.status == ATTENTION_STATUS\]", "if False]", "needs_attention returns nothing"),
    ("models.py", r"if \w+ < 0:", "if False:", "negative values are accepted"),
    ("loaders.py", r'\n\s*"rejected": len\(errors\),', "", "the summary loses its 'rejected' count"),
]
caught, missed = [], []
for file_name, pattern, replacement, story in BUGS:
    tmp = Path(tempfile.mkdtemp())
    shutil.copytree(ROOT / "src" / "app", tmp / "app")
    target = tmp / "app" / file_name
    text = target.read_text(encoding="utf-8")
    new_text, count = re.subn(pattern, replacement, text, count=1)
    if count == 0:
        missed.append(story + " (could not plant: code looks different)")
        continue
    target.write_text(new_text, encoding="utf-8")
    env = {"PYTHONPATH": str(tmp)}
    where = subprocess.run([sys.executable, "-c", "import app; print(app.__file__)"],
                           env=dict(os.environ, **env), capture_output=True, text=True).stdout
    if str(tmp) not in where:
        missed.append(story + " (could not plant: app imported from elsewhere)")
        continue
    _, bug_code = run_pytest(env)
    (caught if bug_code != 0 else missed).append(story)
if not missed:
    ok("Your tests catch all 3 planted bugs")
else:
    todo("Tests miss: " + "; ".join(missed))

# 7 - the whole suite is green
counts = {k: list(results.values()).count(k) for k in ("passed", "failed", "skipped")}
if counts["passed"] >= 13 and counts["failed"] == 0 and counts["skipped"] == 0:
    ok(f"uv run pytest: {counts['passed']} passed, 0 failed, 0 skipped")
else:
    todo(f"uv run pytest: {counts['passed']} passed, {counts['failed']} failed, {counts['skipped']} skipped (need 13+ passed, none failed or skipped)")

print(f"\n{passed} of {total} checks passed.")
if passed == total:
    print("\nDone. Commit tests/ and check_tests.py, then open the pull request.")
