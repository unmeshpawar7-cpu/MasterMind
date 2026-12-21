# Module 4 | CSV and JSON loaders
"""Module 4 lab self-check. Run from the repository root:  uv run python check_loaders.py"""
import io
import json
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT / "src"))

from app import loaders  # noqa: E402
from app.sample_data import EXPECTED, FIELDS, APP  # noqa: E402

CSV_FILE = ROOT / "data" / "tickets.csv"
JSON_FILE = ROOT / "data" / "tickets.json"
passed, total = 0, 7


def ok(msg):
    global passed
    passed += 1
    print(f"[PASS] {msg}")


def todo(msg):
    print(f"[TODO] {msg}")


def quiet(func, *args):
    """Call func while capturing anything it prints."""
    buf = io.StringIO()
    with redirect_stdout(buf):
        result = func(*args)
    return result, buf.getvalue()


print(f"Checking the {APP} file loader\n")

# 1. uv project
py = ROOT / "pyproject.toml"
if py.exists() and (ROOT / "uv.lock").exists() and "pytest" in py.read_text():
    ok("uv project ready: pyproject.toml, uv.lock and pytest as a dev dependency")
else:
    todo("step 1: copy pyproject.toml, run uv sync, then uv add --dev pytest")

# 2. read_csv and read_json
try:
    c = loaders.read_csv(CSV_FILE)
    j = loaders.read_json(JSON_FILE)
    if len(c) == 8 and len(j) == 8 and list(c[0].keys()) == FIELDS and all(isinstance(v, str) for v in c[0].values()):
        ok("read_csv and read_json each return 8 rows as dicts of text")
    else:
        todo(f"TODO 2: expected 8 rows from each file with keys {FIELDS}; got {len(c)} and {len(j)}")
except NotImplementedError as err:
    todo(f"{err}: not written yet")
except Exception as err:
    todo(f"TODO 2 crashed: {type(err).__name__}: {err}")

# 3. read_rows dispatch and errors
try:
    rows, _ = quiet(loaders.read_rows, str(CSV_FILE))
    rows_j, _ = quiet(loaders.read_rows, JSON_FILE)
    errs = []
    for bad, exc in [(ROOT / "data" / "nope.csv", FileNotFoundError), (ROOT / "pyproject.toml", ValueError)]:
        try:
            quiet(loaders.read_rows, bad)
            errs.append(f"{bad.name} did not raise {exc.__name__}")
        except exc:
            pass
    if len(rows) == 8 and len(rows_j) == 8 and not errs:
        ok("read_rows picks the reader by suffix and raises for missing or unsupported files")
    else:
        todo("TODO 3: " + ("; ".join(errs) or "read_rows should return 8 rows for both files"))
except NotImplementedError as err:
    todo(f"{err}: not written yet")
except Exception as err:
    todo(f"TODO 3 crashed: {type(err).__name__}: {err}")

# 4. load_records gives the same answer from both files, and write_summary writes JSON
try:
    (rc, ec), _ = quiet(loaders.load_records, CSV_FILE)
    (rj, ej), _ = quiet(loaders.load_records, JSON_FILE)
    same = len(rc) == len(rj) == EXPECTED["valid"] and len(ec) == len(ej) == EXPECTED["errors"]
    with tempfile.TemporaryDirectory() as tmp:
        out = loaders.write_summary(rc, ec, Path(tmp) / "nested" / "summary.json")
        data = json.loads(Path(out).read_text())
    if same and data["records"] == EXPECTED["valid"] and data["by_status"] == EXPECTED["counts"]:
        ok("CSV and JSON load the same records, and write_summary writes the report (making folders)")
    else:
        todo("TODO 4: write_summary must create missing folders and write the summary as JSON")
except NotImplementedError as err:
    todo(f"{err}: not written yet")
except Exception as err:
    todo(f"TODO 4 crashed: {type(err).__name__}: {err}")

# 5. closure
try:
    is_att = loaders.make_status_filter(" NEW ")
    (recs, _), _ = quiet(loaders.load_records, JSON_FILE)
    ids = [getattr(r, FIELDS[0]) for r in recs if is_att(r)]
    if ids == EXPECTED["attention"]:
        ok("make_status_filter returns a working filter function (a closure)")
    else:
        todo(f"TODO 5a: filtering by 'new' should give {EXPECTED['attention']}, got {ids}")
except NotImplementedError as err:
    todo(f"{err}: not written yet")
except Exception as err:
    todo(f"TODO 5a crashed: {type(err).__name__}: {err}")

# 6. decorator
try:
    _, printed = quiet(loaders.read_rows, CSV_FILE)
    if loaders.read_rows.__name__ == "read_rows" and "read_rows took" in printed:
        ok("@timed prints how long read_rows took and keeps its name")
    else:
        todo("TODO 5b: @timed should print 'read_rows took ...s' and use @wraps(func)")
except NotImplementedError as err:
    todo(f"TODO 5b: finish {err} first")
except Exception as err:
    todo(f"TODO 5b crashed: {type(err).__name__}: {err}")

# 7. the command line
try:
    from app import cli
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "summary.json"
        code, printed = quiet(cli.main, ["app.cli", str(CSV_FILE), str(out)])
        good = code == 0 and out.exists() and "records loaded" in printed
    if good:
        ok("python -m app.cli writes the summary report")
    else:
        todo("the command line did not write the report: finish TODOs 2-4 first")
except NotImplementedError as err:
    todo(f"command line: finish {err} first")
except Exception as err:
    todo(f"cli crashed: {type(err).__name__}: {err}")

print(f"\n{passed} of {total} checks passed.")
if passed == total:
    print("\nTry it yourself:")
    print("  uv run python -m app.cli data/tickets.csv")
    print("  uv run python -m app.cli data/tickets.json reports/from_json.json")
