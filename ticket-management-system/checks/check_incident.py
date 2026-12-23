"""Self-checker and score for Module 30, the individual operational checkpoint.

Run from the repository root, with your own name:  uv run python check_incident.py --who YOURNAME
Six PASS/TODO lines and a score out of 20 (pass mark 14). Lines 1-5: Day 14; line 6: Day 16.
Line 3 asks the running stack whether your incident is fixed (tools/incident.py verify), if not already recorded.
"""
import argparse
import base64
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path.cwd()
FILES = ["tools/incident.py", "tools/drift_incident.py", "tools/runbook_lint.py", "tools/postmortem_lint.py", "tools/backup.py",
         "docs/observability/runbook.md", "docs/incidents/TEMPLATE-incident.md", "docs/incidents/TEMPLATE-postmortem.md",
         "docs/incidents/TEMPLATE-model-incident.md", "deploy/observability/alerts.yml"]
CAUSE = {0: None, 1: "A", 2: "B", 3: "C", 4: "D"}
MODEL = {1: ("bug", "fix-pipeline", 0), 2: ("drift", "retrain", 1)}
passed, score = 0, 0


def line(ok: bool, msg: str, points: int = 0) -> None:
    global passed, score
    passed += ok
    score += points
    print(f"[{'PASS' if ok else 'TODO'}] {msg}" + (f"  (+{points})" if points else ""))


def run(args) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable] + args, capture_output=True, text=True, cwd=ROOT, timeout=300, stdin=subprocess.DEVNULL)


def field(doc: str, label: str) -> str:
    m = re.search(rf"^- {re.escape(label)}[^:]*:\s*(.*)$", doc, re.M)
    return m.group(1).strip() if m else ""


def state(path: Path) -> dict | None:
    return json.loads(base64.b64decode(path.read_text())) if path.exists() else None


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--who", required=True)
    who = re.sub(r"[^a-z0-9]+", "-", p.parse_args().who.lower()).strip("-")
    print(f"Checking the operational checkpoint for {who}\n")

    missing = [f for f in FILES if not (ROOT / f).exists()]
    line(not missing, "files in place" + (f": missing {', '.join(missing[:3])}" if missing else f": {len(FILES)} files"))

    r = run(["tools/runbook_lint.py"])
    first = next((l.strip("- ").strip() for l in r.stdout.splitlines() if l.strip().startswith("-")), "")
    line(r.returncode == 0, "runbook (squad): " + (r.stdout.strip().splitlines()[-1] if r.returncode == 0 else f"{first} (docs/observability/runbook.md)"), 2 if r.returncode == 0 else 0)

    st = state(ROOT / ".incident" / f"{who}.state")
    if st is None:
        line(False, f"incident: not started: uv run python tools/incident.py start --who {who}")
    else:
        if not st["resolved"]:
            run(["tools/incident.py", "verify", "--who", who])
            st = state(ROOT / ".incident" / f"{who}.state")
        if st["resolved"]:
            minutes = (datetime.fromisoformat(st["resolved"]) - datetime.fromisoformat(st["started"])).total_seconds() / 60
            in_time = minutes <= 35
            line(True, f"incident: service restored in {minutes:.0f} minutes" + ("" if in_time else " (over 35: no time points)"), 4 + (2 if in_time else 0))
        else:
            line(False, f"incident: not fixed yet: uv run python tools/incident.py verify --who {who}")

    notes = (ROOT / "docs/incidents" / f"{who}-incident.md")
    doc = notes.read_text(encoding="utf-8") if notes.exists() else ""
    if st is None or not doc:
        line(False, f"incident notes: docs/incidents/{who}-incident.md not found")
    else:
        right = field(doc, "Cause").upper()[:1] == CAUSE[st["scenario"]]
        complete = "TODO" not in doc and len(re.findall(r"^- \d{1,2}:\d{2} ", doc, re.M)) >= 3 and len(field(doc, "Evidence")) >= 15
        pts = (3 if right else 0) + (2 if complete else 0)
        if right and complete:
            line(True, "incident notes: cause right, evidence, fix, check and timeline written", pts)
        else:
            line(False, "incident notes: " + ("check the cause against your evidence; " if not right else "") +
                 ("fill every line, three timed timeline lines, and real evidence" if not complete else ""), pts)

    pm = ROOT / "docs/incidents" / f"{who}-postmortem.md"
    r = run(["tools/postmortem_lint.py", str(pm)]) if pm.exists() else None
    if r is None:
        line(False, f"postmortem: copy docs/incidents/TEMPLATE-postmortem.md to docs/incidents/{who}-postmortem.md")
    else:
        first = next((l.strip("- ").strip() for l in r.stdout.splitlines() if l.strip().startswith("-")), "")
        line(r.returncode == 0, "postmortem: " + ("complete, blameless, actions with owners and dates" if r.returncode == 0 else first), 3 if r.returncode == 0 else 0)

    mst = state(ROOT / ".incident" / f"{who}-model.state")
    mnotes = ROOT / "docs/incidents" / f"{who}-model-incident.md"
    mdoc = mnotes.read_text(encoding="utf-8") if mnotes.exists() else ""
    if mst is None or not mdoc:
        line(False, f"model incident (Day 16): uv run python tools/drift_incident.py start --who {who}, then fill {mnotes.name}")
    else:
        kind, action, idx = MODEL[mst["scenario"]]
        try:
            entry = json.loads((ROOT / "models/registry.json").read_text())["models"]["risk"]
            feature = json.loads((ROOT / "models" / entry[0]["file"]).read_text())["features"][idx]
        except Exception:  # noqa: BLE001
            feature = "?"
        k_ok = field(mdoc, "Data bug or real drift").lower().startswith(kind)
        a_ok = field(mdoc, "Action").lower().startswith(action)
        f_ok = field(mdoc, "Feature that changed").strip("`* ") == feature
        pts = (3 if k_ok and a_ok else 0) + (1 if f_ok else 0)
        if k_ok and a_ok and f_ok and "TODO" not in mdoc:
            line(True, f"model incident: {kind}, in {feature}; action {action}", pts)
        else:
            line(False, "model incident: " + ("TODO left; " if "TODO" in mdoc else "") + ("check bug or drift, and the action; " if not (k_ok and a_ok) else "")
                 + ("check which feature changed" if not f_ok else ""), pts)

    print(f"\n{passed} of 6 checks passed")
    print(f"Checkpoint score: {score} of 20 (pass mark 14)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
