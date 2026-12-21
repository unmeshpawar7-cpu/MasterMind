# Module 9 | Day 5 | Transformation
"""Self-checker for the Module 9 Day 5 lab: reshaping, SQL vs pandas, speed, Polars.

Run from the repository root:  uv run python check_transform.py
"""
import json
import sqlite3
import sys
import time
from pathlib import Path

ROOT = Path.cwd()
EXPECTED = json.loads(r"""{"pivot": {"Bluebell Bank": [85.4, 79.0, 0.0], "Delta Freight": [29.4, 27.7, 13.8], "Metro Clinic": [28.1, 70.6, 26.7], "Northwind": [59.9, 128.4, 3.6], "Pine Hotels": [39.5, 0.0, 0.0], "Sunrise School": [28.8, 27.1, 31.6]}, "monthly": [["2026-11", 11, 200.4], ["2026-12", 10, 262.9], ["2027-01", 9, 216.3]], "party_totals": [["Northwind", 7, 191.9], ["Bluebell Bank", 6, 164.4], ["Metro Clinic", 5, 125.4], ["Sunrise School", 5, 87.5], ["Delta Freight", 4, 70.9], ["Pine Hotels", 3, 39.5]]}""")
passed = 0
total = 7


def ok(msg):
    global passed
    passed += 1
    print(f"[PASS] {msg}")


def todo(msg):
    print(f"[TODO] {msg}")


def attempt(label, fn):
    try:
        return fn()
    except NotImplementedError as err:
        todo(f"{err}: {label}")
    except Exception as err:  # noqa: BLE001
        todo(f"{label}: {type(err).__name__}: {err}")
    return None


print("Checking your transformations\n")
try:
    import numpy as np
    import pandas as pd
    import polars as pl
    from app import transform as t
except Exception as err:  # noqa: BLE001
    print(f"[TODO] Step 1: {err}. Did you run: uv add pandas polars ?")
    print(f"\n0 of {total} checks passed.")
    sys.exit(1)

if not t.CLEAN_FILE.exists():
    todo(f"Step 1: run uv run python -m app.clean first ({t.CLEAN_FILE} is missing)")
    print(f"\n{passed} of {total} checks passed.")
    sys.exit(1)
df = t.read_clean()
ok(f"pandas {pd.__version__} and Polars {pl.__version__}; {len(df)} clean rows")

# 2 - pivot
p = attempt("by_party_status", lambda: t.by_party_status(df))
if p is not None:
    got = {str(k): [round(float(x), 2) for x in v] for k, v in zip(p.index, p.values.tolist())}
    if list(p.columns) == t.STATUSES and got == EXPECTED["pivot"]:
        ok(f"TODO 1: a {p.shape[0]} x {p.shape[1]} table, {t.PARTY} by status")
    else:
        todo(f"TODO 1: columns {list(p.columns)}; check index={t.PARTY}, columns=status, values={t.NUM}, sum")

# 3 - monthly
m = attempt("monthly_totals", lambda: t.monthly_totals(df))
if m is not None:
    got = [[str(r["month"]), int(r["n"]), round(float(r["total"]), 2)] for _, r in m.iterrows()]
    if got == EXPECTED["monthly"]:
        ok(f"TODO 2: {len(got)} months, from {got[0][0]} to {got[-1][0]}")
    else:
        todo(f"TODO 2: monthly_totals gave {got}")

# 4 - pandas and SQL agree
pt = attempt("party_totals", lambda: t.party_totals(df))
sql_rows = None
sql_file = ROOT / "sql" / "transform" / "party_totals.sql"
if sql_file.exists():
    conn = sqlite3.connect(":memory:")
    df.assign(**{t.DATE: df[t.DATE].dt.strftime("%Y-%m-%d")}).to_sql("records", conn, index=False)
    try:
        sql_rows = [list(r) for r in conn.execute(sql_file.read_text(encoding="utf-8")).fetchall()]
    except sqlite3.Error as err:
        todo(f"TODO 4: SQL error: {err}")
if pt is not None and sql_rows is not None:
    pd_rows = [[str(r[t.PARTY]), int(r["n"]), round(float(r["total"]), 2)] for _, r in pt.iterrows()]
    sql_norm = [[str(a), int(b), round(float(c), 2)] for a, b, c in sql_rows] if sql_rows and len(sql_rows[0]) == 3 else sql_rows
    if pd_rows == EXPECTED["party_totals"] and sql_norm == EXPECTED["party_totals"]:
        ok("TODOs 3-4: pandas and SQL give the same party totals")
    elif pd_rows != EXPECTED["party_totals"]:
        todo(f"TODO 3: party_totals gave {pd_rows[:2]}..., expected {EXPECTED['party_totals'][:2]}...")
    else:
        todo(f"TODO 4: party_totals.sql gave {sql_rows[:2]}..., expected {EXPECTED['party_totals'][:2]}...")

# 5 - vectorised: same answer, much faster
big = pd.DataFrame({t.NUM: np.random.default_rng(9).uniform(0, t.THRESHOLD * 2, 200_000)})
v = attempt("flag_large_vectorised", lambda: t.flag_large_vectorised(big))
if v is not None:
    start = time.perf_counter(); slow = t.flag_large_loop(big); loop_s = time.perf_counter() - start
    start = time.perf_counter(); fast = t.flag_large_vectorised(big); vec_s = time.perf_counter() - start
    if bool((slow.values == fast.values).all()) and vec_s * 5 < loop_s:
        ok(f"TODO 5: same 200,000 answers; loop {loop_s:.3f}s, vectorised {vec_s:.4f}s ({loop_s / max(vec_s, 1e-6):.0f}x faster)")
    else:
        todo(f"TODO 5: answers equal: {bool((slow.values == fast.values).all())}; loop {loop_s:.3f}s vs {vec_s:.3f}s")

# 6 - Polars agrees
pol = attempt("party_totals_polars", lambda: t.party_totals_polars())
if pol is not None:
    rows = [[str(a), int(b), round(float(c), 2)] for a, b, c in pol.select([t.PARTY, "n", "total"]).rows()]
    if rows == EXPECTED["party_totals"]:
        ok("TODO 6: Polars gives the same party totals")
    else:
        todo(f"TODO 6: Polars gave {rows[:2]}...")

# 7 - the command writes the three reports
if passed == 6:
    try:
        rc = t.main()
        files = [ROOT / "reports" / f for f in ("by_party_status.csv", "monthly.csv", "party_totals.csv")]
        if rc == 0 and all(f.exists() for f in files):
            ok("python -m app.transform writes the three reports")
        else:
            todo("Step 7: the reports were not written")
    except Exception as err:  # noqa: BLE001
        todo(f"Step 7: {err}")
else:
    todo("Step 7: the reports (needs TODOs 1-6 first)")

print(f"\n{passed} of {total} checks passed.")
if passed == total:
    print("\nDone. Commit transform.py and sql/transform/, then open the pull request.")
