# Module 5 | Day 3 | Gate 1 debugging and logging
"""Self-checker for Gate 1 (Module 5, Day 3): bug hunt and logging.

Run from the repository root:  uv run python check_gate1.py
"""
import os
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


def git(*args):
    proc = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    return proc.returncode, proc.stdout.strip()


def run_pytest():
    report = Path(tempfile.mkdtemp()) / "report.xml"
    subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                    f"--junitxml={report}", "tests"], cwd=ROOT, capture_output=True, text=True)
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
    return results


if not (ROOT / "tests" / "test_digest.py").exists():
    print("Run this from the repository root, after copying the Gate 1 files in.")
    sys.exit(1)

print("Checking Gate 1: bug hunt and logging\n")
results = run_pytest()
good = lambda name: results.get(name) == "passed"

# 1 - working on your own branch
code, branch = git("branch", "--show-current")
if code == 0 and branch.startswith("gate1-"):
    ok(f"Working on your own branch: {branch}")
else:
    todo("Step 1: create your branch: git switch -c gate1-<your-name>")

# 2-4 - the three bugs
if good("test_group_by_status"):
    ok("Bug 1 fixed: group_by_status")
else:
    todo("Bug 1: test_group_by_status fails. Read the stack trace from the bottom up.")
if good("test_top_n"):
    ok("Bug 2 fixed: top_n")
else:
    todo("Bug 2: test_top_n fails. Compare what you got with what was expected.")
if good("test_days_from_today"):
    ok("Bug 3 fixed: days_from_today")
else:
    todo("Bug 3: test_days_from_today fails. Pause it with breakpoint() and look at the values.")

# 5-6 - logging
if good("test_each_rejected_row_is_a_warning"):
    ok("Each rejected row is logged as a WARNING by app.loaders")
else:
    todo("TODO 4: logger = logging.getLogger(__name__), and a WARNING per rejected row")
if good("test_load_and_summary_are_info"):
    ok("The load and the summary are logged at INFO")
else:
    todo("TODO 5: INFO lines for '<n> records loaded, <m> rejected' and 'summary written to'")

# 7 - everything green and committed
failed = [k for k, v in results.items() if v != "passed"]
_, status = git("status", "--porcelain")
_, ahead = git("rev-list", "--count", "main..HEAD")
if results and not failed and status == "" and ahead not in ("", "0"):
    ok(f"All {len(results)} tests pass and your work is committed ({ahead} commit(s) ahead of main)")
else:
    why = []
    if failed:
        why.append(f"{len(failed)} test(s) not passing")
    if status:
        why.append("uncommitted changes (git status)")
    if ahead in ("", "0"):
        why.append("no commits on your branch yet")
    todo("Step 7: " + ", ".join(why))

print(f"\n{passed} of {total} checks passed.")
if passed == total:
    print("\nDone. Push your branch and open a pull request titled 'Gate 1 - <your name>'.")
