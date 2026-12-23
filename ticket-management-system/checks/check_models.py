"""Module 3 lab self-check. Run from the repository root:  python check_models.py"""
import dataclasses
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from app import models            # noqa: E402
from app.sample_data import ROWS, EXPECTED, APP, CLASS_NAME, FIELDS  # noqa: E402

passed = 0
total = 5


def ok(msg):
    global passed
    passed += 1
    print(f"[PASS] {msg}")


def todo(msg):
    print(f"[TODO] {msg}")


print(f"Checking the {APP} model\n")

# 1. dataclass
cls = getattr(models, CLASS_NAME, None)
if cls and dataclasses.is_dataclass(cls) and [f.name for f in dataclasses.fields(cls)] == FIELDS:
    ok(f"{CLASS_NAME} is a dataclass with fields {FIELDS}")
else:
    todo(f"TODO 1: make {CLASS_NAME} a dataclass with fields {FIELDS}, in that order")

# 2. parse_record on a good and a bad row
try:
    rec = models.parse_record(ROWS[0])
    good = isinstance(rec, cls) and isinstance(getattr(rec, FIELDS[3]), date)
    try:
        models.parse_record(ROWS[-1])  # last row is missing its date
        bad_raises = False
    except ValueError:
        bad_raises = True
    if good and bad_raises:
        ok("parse_record builds a record and raises ValueError on a bad row")
    else:
        todo("TODO 2: parse_record must return a record with a real date, and raise ValueError for bad rows")
except NotImplementedError:
    todo("TODO 2: parse_record is not written yet")
except Exception as err:  # show beginners the real error
    todo(f"TODO 2: parse_record crashed: {type(err).__name__}: {err}")

# 3. load_all
try:
    records, errors = models.load_all(ROWS)
    if len(records) == EXPECTED["valid"] and len(errors) == EXPECTED["errors"]:
        ok(f"load_all keeps {len(records)} good records and reports {len(errors)} errors")
    else:
        todo(f"TODO 3: load_all should give {EXPECTED['valid']} records and {EXPECTED['errors']} errors, "
             f"got {len(records)} and {len(errors)}")
except Exception as err:
    records, errors = [], []
    todo(f"TODO 3: load_all crashed: {type(err).__name__}: {err}")

# 4. comprehensions
try:
    c = models.count_by_status(records)
    a = models.needs_attention(records)
    t = models.total_value(records)
    if c == EXPECTED["counts"] and a == EXPECTED["attention"] and t == EXPECTED["total"]:
        ok("count_by_status, needs_attention and total_value are correct")
    else:
        todo(f"TODO 4: expected counts {EXPECTED['counts']}, attention {EXPECTED['attention']}, total {EXPECTED['total']}; "
             f"got {c}, {a}, {t}")
except NotImplementedError as err:
    todo(f"{err}: not written yet")
except Exception as err:
    todo(f"TODO 4 crashed: {type(err).__name__}: {err}")

# 5. helpful error messages
bad_ids = EXPECTED["bad_ids"]
if errors and len(errors) == len(bad_ids) and all(i in e for i, e in zip(bad_ids, errors)):
    ok("every error message names the record it came from")
else:
    todo(f"each error message should include the record's ID ({', '.join(bad_ids)})")

print(f"\n{passed} of {total} checks passed.")
if passed == total:
    print("\nReport")
    for status, n in models.count_by_status(records).items():
        print(f"  {status:<12}{n}")
    print(f"  needs attention: {', '.join(models.needs_attention(records))}")
    print(f"  total {FIELDS[2]}: {models.total_value(records)}")
    print("  rejected rows:")
    for e in errors:
        print(f"    - {e}")
