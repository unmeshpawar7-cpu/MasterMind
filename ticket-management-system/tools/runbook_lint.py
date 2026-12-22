"""Lint the runbook (Module 30): every alert's runbook_url has a section, and every section is usable at 3 a.m.

Run:  uv run python tools/runbook_lint.py
Each section needs Symptoms, First checks (with at least two commands in `backticks`), Fixes and Escalate.
"""
import re
import sys
from pathlib import Path

import yaml

RUNBOOK = Path("docs/observability/runbook.md")
REQUIRED = ["high-error-rate", "slow-requests", "rollback-release", "restore-data"]


def sections(text: str) -> dict[str, str]:
    parts = re.split(r"^## +(\S+)\s*$", text, flags=re.M)
    return {parts[i].strip(): parts[i + 1] for i in range(1, len(parts) - 1, 2)}


def problems(name: str, body: str) -> list[str]:
    found = []
    for field in ("Symptoms", "First checks", "Fixes", "Escalate"):
        m = re.search(rf"^- {field}:\s*(.*)$", body, re.M)
        if not m or not m.group(1).strip() or "TODO" in m.group(1):
            found.append(f"{field}: write it")
    checks = re.search(r"^- First checks:\s*(.*)$", body, re.M)
    if checks and "TODO" not in checks.group(1) and len(re.findall(r"`[^`]+`", checks.group(1))) < 2:
        found.append("First checks: at least two commands, each in `backticks`")
    return found


def main() -> int:
    text = RUNBOOK.read_text(encoding="utf-8") if RUNBOOK.exists() else ""
    secs = sections(text)
    alerts = yaml.safe_load(open("deploy/observability/alerts.yml", encoding="utf-8")) if Path("deploy/observability/alerts.yml").exists() else {}
    urls = [r.get("annotations", {}).get("runbook_url", "") for g in (alerts or {}).get("groups", []) for r in g.get("rules", [])]
    anchors = [u.split("#", 1)[1] for u in urls if "#" in u]
    bad = 0
    for name in dict.fromkeys(REQUIRED + anchors):
        if name not in secs:
            print(f"FIX  {name}\n       - no section '## {name}'" + (" (an alert's runbook_url points here)" if name in anchors else ""))
            bad += 1
            continue
        found = problems(name, secs[name])
        print(f"{'FIX' if found else 'ok '}  {name}")
        for p in found:
            print(f"       - {p}")
        bad += bool(found)
    print(f"\n{len(dict.fromkeys(REQUIRED + anchors))} section(s), {bad} to fix")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
