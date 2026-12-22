"""Lint a postmortem (Module 30): complete, blameless, with owned and dated actions.

Run:  uv run python tools/postmortem_lint.py docs/incidents/YOURNAME-postmortem.md
"""
import re
import sys
from pathlib import Path

SECTIONS = ["Summary", "Impact", "Timeline", "Root cause", "What went well", "What went wrong", "Action items"]
BLAME = [r"\bcareless", r"\bshould have\b", r"\bshouldn't have\b", r"\bfault\b", r"\bblame", r"\bhuman error\b", r"\bstupid\b",
         r"\bforgot\b", r"\bincompetent\b", r"\blazy\b", r"\bmistake by\b", r"\bdidn't bother\b"]


def problems(text: str) -> list[str]:
    found = []
    body = "\n".join(l for l in text.splitlines() if not l.startswith("Blameless:"))
    if "TODO" in text:
        found.append(f"{text.count('TODO')} TODO left")
    for s in SECTIONS:
        if not re.search(rf"^## +{re.escape(s)}", text, re.M):
            found.append(f"missing section: {s}")
    times = re.findall(r"^- \d{1,2}:\d{2} ", text, re.M)
    if len(times) < 3:
        found.append("Timeline: at least three lines that start with a time (- 09:30 ...)")
    for pattern in BLAME:
        m = re.search(pattern, body, re.I)
        if m:
            found.append(f"blaming language: '{m.group(0)}': describe what the system allowed, not who failed")
    actions = re.findall(r"^\|(?!\s*Action\s*\|)(?!\s*-)(.+)\|(.+)\|(.+)\|\s*$", text.split("## Action items")[-1], re.M)
    good = [a for a in actions if a[0].strip() and a[1].strip() and re.search(r"\d{4}-\d{2}-\d{2}", a[2])]
    if len(good) < 2:
        found.append("Action items: at least two, each with an owner (a role) and a due date (YYYY-MM-DD)")
    return found


def main() -> int:
    files = [Path(p) for p in sys.argv[1:]] or sorted(Path("docs/incidents").glob("*-postmortem.md"))
    bad = 0
    for f in files:
        found = problems(f.read_text(encoding="utf-8"))
        print(f"{'FIX' if found else 'ok '}  {f.name}")
        for p in found:
            print(f"       - {p}")
        bad += bool(found)
    if not files:
        print("no postmortem yet: copy docs/incidents/TEMPLATE-postmortem.md to docs/incidents/YOURNAME-postmortem.md")
        return 1
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
