# Module 10 | Day 5 | Data contracts and quality checks
"""Self-checker for the Module 10 lab: the data contract, quarantine and the quality gate.

Run from the repository root:  uv run python check_contract.py
"""
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path.cwd()
EXPECTED = json.loads(r"""{"metrics": {"row_count": 40, "completeness": {"ticket_id": 1.0, "customer": 0.95, "estimate_hours": 0.975, "opened_on": 0.975, "status": 0.975}, "validity": 0.75, "uniqueness": 1.0, "freshness_hours": 1.0}, "good_row": {"ticket_id": "T-101", "customer": "Northwind", "estimate_hours": 20.5, "opened_on": "2026-11-19", "status": "in_progress"}, "bad_cases": {"id_pattern": {"ticket_id": "T_101"}, "empty_name": {"customer": "   "}, "negative": {"estimate_hours": -20}, "nan": {"estimate_hours": NaN}, "status": {"status": "paid"}, "date_window": {"opened_on": "2031-05-01"}}}""")
AS_OF = "2026-12-15T09:00:00"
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
        todo(f"{label}: {type(err).__name__}: {str(err).splitlines()[0]}")
    return None


print("Checking your data contract\n")
try:
    import pandas as pd
    import pandera
    import pydantic
    from pydantic import ValidationError
    from app import contract as c
    from app import dq
    from app import ingest
except Exception as err:  # noqa: BLE001
    print(f"[TODO] Step 1: {err}. Did you run: uv add pydantic pandera ?")
    print(f"\n0 of {total} checks passed.")
    sys.exit(1)

if ingest.BATCH_FILE.exists() and (ROOT / "src" / "app" / "clean.py").exists():
    ok(f"pydantic {pydantic.VERSION} and pandera {pandera.__version__}; the batch file is in place")
else:
    todo(f"Step 1: copy {ingest.BATCH_FILE} from the kit (and keep Module 9's clean.py)")
    print(f"\n{passed} of {total} checks passed.")
    sys.exit(1)

Row = getattr(c, "TicketRow")
GOOD = EXPECTED["good_row"]


def refused(change):
    try:
        Row.model_validate({**GOOD, **change})
        return False
    except ValidationError:
        return True


# 2 - row rules
bad_cases = {k: v for k, v in EXPECTED["bad_cases"].items()}
results = attempt("the row model", lambda: {name: refused(change) for name, change in bad_cases.items()})
if results is not None:
    accepts_good = not refused({})
    missed = [name for name, r in results.items() if not r and name != "date_window"]
    if accepts_good and not missed:
        ok("TODO 1: the row model accepts a good row and refuses bad IDs, names, numbers, NaN and statuses")
    else:
        todo(f"TODO 1: accepts the good row: {accepts_good}; still accepts: {', '.join(missed) or '-'}")

# 3 - date window
if results is not None:
    if results.get("date_window") and not refused({c.DATE: "2028-12-31"}):
        ok("TODO 2: dates outside 2026-01-01 to 2028-12-31 are refused; the last day is accepted")
    else:
        todo("TODO 2: a date in 2031 must be refused with 'outside the contract window'")

# 4 - table rules
table = pd.DataFrame({c.ID: [GOOD[c.ID], GOOD[c.ID]], c.PARTY: ["A", ""], c.NUM: [1.0, -1.0],
                      c.DATE: pd.to_datetime(["2026-12-20", "2031-01-01"]), "status": [GOOD["status"], "lost"]})
fine = pd.DataFrame({c.ID: [GOOD[c.ID]], c.PARTY: ["A"], c.NUM: [1.0],
                     c.DATE: pd.to_datetime(["2026-12-20"]), "status": [GOOD["status"]]})
problems = attempt("validate_table", lambda: c.validate_table(table))
if problems is not None:
    cols = {p.split(":")[0] for p in problems}
    clean = c.validate_table(fine)
    if cols >= {c.ID, c.PARTY, c.NUM, c.DATE, "status"} and not clean:
        ok(f"TODO 3: the table rules catch {len(problems)} problems across all five columns")
    else:
        todo(f"TODO 3: problems found only in {sorted(cols) or 'no column'}; a good table gives {clean}")

# 5 - metrics
batch = None
try:
    from app.clean import parse_date, parse_number, read_raw, remove_duplicates, tidy_text
    batch = tidy_text(read_raw(ingest.BATCH_FILE))
    batch[c.NUM] = parse_number(batch[c.NUM])
    batch[c.DATE] = parse_date(batch[c.DATE])
    batch = remove_duplicates(batch)
    good, quarantined = c.validate_rows(batch)
except Exception as err:  # noqa: BLE001
    todo(f"Step 5: the batch could not be read with Module 9's clean.py: {err}")
metrics = None
if batch is not None:
    metrics = attempt("compute_metrics", lambda: dq.compute_metrics(batch, good, AS_OF))
    if metrics is not None:
        if metrics == EXPECTED["metrics"]:
            ok(f"TODO 4: metrics: validity {metrics['validity']}, lowest completeness {min(metrics['completeness'].values())}, freshness {metrics['freshness_hours']} h")
        else:
            todo(f"TODO 4: metrics {metrics}, expected {EXPECTED['metrics']}")

# 6 - the gate
gate_bad = {"row_count": 12, "completeness": {c.ID: 1.0, c.PARTY: 0.8}, "validity": 0.5, "uniqueness": 0.9, "freshness_hours": 73.0}
fails = attempt("quality_gate", lambda: dq.quality_gate(gate_bad))
if fails is not None:
    words = " ".join(fails)
    good_pass = dq.quality_gate(EXPECTED["metrics"]) == []
    if len(fails) == 5 and all(k in words for k in ("row_count", "completeness", "validity", "uniqueness", "freshness")) and good_pass:
        ok("TODO 5: the gate passes the real batch and lists all five problems in a bad one")
    else:
        todo(f"TODO 5: the gate gave {fails} for a bad batch; the real batch passes: {good_pass}")

# 7 - the whole pipeline
if passed == 6:
    res = attempt("ingest.run", lambda: ingest.run(ingest.BATCH_FILE, AS_OF))
    if res is not None:
        want = pd.read_csv(ROOT / "data" / "tickets_db.csv").sort_values(c.ID).reset_index(drop=True)
        have = pd.read_csv(ingest.VALIDATED_FILE).sort_values(c.ID).reset_index(drop=True)
        q = pd.read_csv(ingest.QUARANTINE_FILE)
        same = list(have[c.ID]) == list(want[c.ID]) and (have[c.NUM].round(2) == want[c.NUM].round(2)).all()
        if res["passed"] and same and len(q) == 10 and q["errors"].notna().all():
            ok("python -m app.ingest: gate PASS, 30 accepted rows equal Module 6's data, 10 quarantined with reasons")
        else:
            todo(f"Step 6: passed={res['passed']}, accepted={res['accepted']}, quarantined={len(q)}")
else:
    todo("Step 6: the whole pipeline (needs TODOs 1-5 first)")

print(f"\n{passed} of {total} checks passed.")
if passed == total:
    print("\nDone. Fill in the owners in contracts/, commit, and open the pull request.")
