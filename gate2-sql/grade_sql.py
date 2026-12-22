# Module 13 | Gate 2 | Integrated delivery
"""Grader for the Gate 2 timed SQL lab. Standard library only.

Run in this folder:  uv run python grade_sql.py            (or: python3 grade_sql.py)
                     uv run python grade_sql.py --name "Your Name"     writes gate2_result.json
Each answer runs on a fresh, read-only copy of gate2.sql. The expected results are stored as
fingerprints, so this file does not contain the answers.
"""
import argparse
import hashlib
import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXPECTED = json.loads(r"""{"q1": {"hash": "d642daa358c0b1ff993011ecfdcb79165a4966396c444865deae3a6257cec9c8", "cols": 3}, "q2": {"hash": "90b2b05907fd8fe8d59ab021502417f8f39fabd06d8c5bf1ea53f445aacaa81c", "cols": 3}, "q3": {"hash": "8cd19cc46186875fdb2b772490b0893a06bffd279b0dc7c2e92ef8398969f42a", "cols": 2}, "q4": {"hash": "558cff481f96d0cdd4913fa07e26941ab48596756db7ef0f52a7c84fea69a8f4", "cols": 2}, "q5": {"hash": "b86221b20b7db81f69a027aa48158c2998399976f75ff185366a4d47e108cb07", "cols": 2}, "q6": {"hash": "15488d9b2115ccaa0b123f8d874dcec1d294bd097881f28a92c6d8f036846a2d", "cols": 3}}""")
POINTS = json.loads(r"""{"q1": 1, "q2": 2, "q3": 1.5, "q4": 1.5, "q5": 2, "q6": 2}""")


def normalise(rows):
    return [tuple(round(float(v), 2) if isinstance(v, (int, float)) and not isinstance(v, bool) else
                  (None if v is None else str(v)) for v in r) for r in rows]


def fingerprint(rows):
    return hashlib.sha256(json.dumps(normalise(rows)).encode()).hexdigest()


def database():
    con = sqlite3.connect(":memory:")
    con.executescript((HERE / "gate2.sql").read_text(encoding="utf-8"))
    con.execute("PRAGMA query_only = ON")  # answers may only read
    return con


def grade(key):
    path = HERE / "answers" / f"{key}.sql"
    sql = path.read_text(encoding="utf-8") if path.exists() else ""
    body = "\n".join(l for l in sql.splitlines() if not l.strip().startswith("--")).strip()
    if not body:
        return 0, "not answered yet"
    try:
        rows = database().execute(body.rstrip(";")).fetchall()
    except sqlite3.Error as error:
        return 0, f"SQL error: {error}"
    if rows and len(rows[0]) != EXPECTED[key]["cols"]:
        return 0, f"{len(rows[0])} columns; the question asks for {EXPECTED[key]['cols']}"
    if fingerprint(rows) == EXPECTED[key]["hash"]:
        return POINTS[key], f"correct ({len(rows)} rows)"
    return 0, f"{len(rows)} rows, not the expected result: check filters, joins and ORDER BY"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--name", default=None)
    args = parser.parse_args()
    print("Gate 2 · timed SQL lab\n")
    total, report = 0, {}
    for key in POINTS:
        got, message = grade(key)
        total += got
        report[key] = {"points": got, "message": message}
        mark = "PASS" if got else "TODO"
        print(f"[{mark}] {key.upper()} {got:g}/{POINTS[key]:g}  {message}")
    verdict = "PASS" if total >= 7 else "BELOW THE PASS MARK"
    print(f"\nScore: {total:g} of 10 · pass mark 7 · {verdict}")
    if args.name:
        result = {"name": args.name, "score": total, "passed": total >= 7, "answers": report,
                  "graded_at": datetime.now().isoformat(timespec="seconds")}
        (HERE / "gate2_result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        print("Wrote gate2_result.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
