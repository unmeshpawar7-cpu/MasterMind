# Module 9 | Day 4 | Cleaning
"""Self-checker for the Module 9 Day 4 lab: cleaning the raw export with pandas.

Run from the repository root:  uv run python check_clean.py
"""
import sys
from pathlib import Path

ROOT = Path.cwd()
EXPECTED_FILE = ROOT / "data" / "tickets_db.csv"
passed = 0
total = 7


def ok(msg):
    global passed
    passed += 1
    print(f"[PASS] {msg}")


def todo(msg):
    print(f"[TODO] {msg}")


print("Checking your cleaning pipeline\n")
try:
    import pandas as pd
    from app import clean as c
except Exception as err:  # noqa: BLE001
    print(f"[TODO] Step 1: {err}. Did you run: uv add pandas polars ?")
    print(f"\n0 of {total} checks passed.")
    sys.exit(1)

if c.RAW_FILE.exists() and EXPECTED_FILE.exists():
    raw = c.read_raw()
    ok(f"pandas {pd.__version__} is installed; the raw export has {len(raw)} rows")
else:
    todo(f"Step 1: copy data/raw/ from the kit (and keep {EXPECTED_FILE.name} from Module 6)")
    print(f"\n{passed} of {total} checks passed.")
    sys.exit(1)


def attempt(label, fn):
    try:
        return fn()
    except NotImplementedError as err:
        todo(f"{err}: {label}")
    except Exception as err:  # noqa: BLE001
        todo(f"{label}: {type(err).__name__}: {err}")
    return None


# 2 - tidy text
sample = pd.DataFrame({c.ID: [" X-1 ", "", "X-2"], c.PARTY: [" Blue  River Ltd", "A", "B "], c.NUM: ["1", "2", "3"],
                       c.DATE: ["", "", ""], "status": [" OPEN", "Open", "open"], "exported_at": ["", "", ""]})
t = attempt("tidy_text", lambda: c.tidy_text(sample))
if t is not None:
    if list(t[c.ID].fillna("<NA>")) == ["X-1", "<NA>", "X-2"] and t[c.PARTY].iloc[0] == "Blue River Ltd" \
            and set(t["status"]) == {"open"}:
        ok("TODO 1: text is tidy (spaces, double spaces, status case, empty IDs)")
    else:
        todo(f"TODO 1: tidy_text gave IDs {list(t[c.ID])}, party {t[c.PARTY].iloc[0]!r}, statuses {list(t['status'])}")

# 3 - numbers
n = attempt("parse_number", lambda: c.parse_number(pd.Series(["₹1,200.50", " 953.77 ", "2.5 h", "abc", "", "-50"])))
if n is not None:
    got = [None if pd.isna(v) else float(v) for v in n]
    if got == [1200.5, 953.77, 2.5, None, None, -50.0]:
        ok("TODO 2: numbers parse ('₹1,200.50' -> 1200.5; 'abc' -> NaN)")
    else:
        todo(f"TODO 2: parse_number gave {got}")

# 4 - dates
d = attempt("parse_date", lambda: c.parse_date(pd.Series(["2026-12-20", "20/12/2026", "05/01/2027", "", "31/02/2026"])))
if d is not None:
    got = [None if pd.isna(v) else v.strftime("%Y-%m-%d") for v in d]
    if got == ["2026-12-20", "2026-12-20", "2027-01-05", None, None]:
        ok("TODO 3: both date formats parse; day first for dd/mm/yyyy")
    else:
        todo(f"TODO 3: parse_date gave {got}")

# 5 - duplicates
dup = pd.DataFrame({c.ID: ["A", "A", "B", "B"], "v": [1, 1, 1, 2],
                    "exported_at": ["2026-12-14T09:00:00", "2026-12-14T09:00:00", "2026-12-13T18:00:00", "2026-12-14T10:00:00"]})
r = attempt("remove_duplicates", lambda: c.remove_duplicates(dup))
if r is not None:
    if list(r[c.ID]) == ["A", "B"] and list(r["v"]) == [1, 2]:
        ok("TODO 4: exact repeats removed; the latest export of each ID kept")
    else:
        todo(f"TODO 4: remove_duplicates kept {r[[c.ID, 'v']].values.tolist()}")

# 6 - split valid
s = attempt("split_valid", lambda: c.split_valid(c.tidy_text(raw).assign(
    **{c.NUM: lambda x: c.parse_number(x[c.NUM]), c.DATE: lambda x: c.parse_date(x[c.DATE])})))
if s is not None:
    good_rows, bad_rows = s
    reasons = sorted(bad_rows["reason"].astype(str).str.split(" ").str[0])
    if len(bad_rows) == 7 and "reason" in bad_rows.columns:
        ok(f"TODO 5: 7 bad rows set aside with reasons ({', '.join(sorted(set(bad_rows['reason'].astype(str))))})")
    else:
        todo(f"TODO 5: {len(bad_rows)} rows rejected, expected 7 (each with a reason)")

# 7 - end to end equals the Module 6 data
res = attempt("clean", lambda: c.clean(raw))
if res is not None:
    good, rejected = res
    want = pd.read_csv(EXPECTED_FILE, parse_dates=[c.DATE]).sort_values(c.ID).reset_index(drop=True)
    have = good.sort_values(c.ID).reset_index(drop=True)
    same = (len(have) == len(want) and list(have[c.ID]) == list(want[c.ID])
            and list(have[c.PARTY]) == list(want[c.PARTY]) and list(have["status"]) == list(want["status"])
            and (have[c.NUM].astype(float).round(2) == want[c.NUM].astype(float).round(2)).all()
            and (pd.to_datetime(have[c.DATE]) == want[c.DATE]).all())
    if same and len(rejected) == 7:
        ok(f"clean(): {len(raw)} raw rows -> {len(good)} clean rows that match Module 6's data exactly, 7 rejected")
    else:
        todo(f"Step 6: clean() gave {len(good)} rows and {len(rejected)} rejected; expected 30 matching {EXPECTED_FILE.name}, and 7")

print(f"\n{passed} of {total} checks passed.")
if passed == total:
    print("\nDone. Run uv run python -m app.clean, commit, and open the pull request.")
