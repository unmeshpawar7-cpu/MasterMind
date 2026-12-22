"""Lint the acceptance criteria in a spec: are they testable?

Run from the repository root:  uv run python tools/spec_lint.py docs/api-spec-v1.md

A criterion passes when it
  - says when (the action) and then (the result), and
  - names something you can check: a status code, a count, a field or a `literal`, and
  - uses no vague words ("fast", "properly", "user-friendly", "etc." ...).
"""
import re
import sys
from pathlib import Path

VAGUE = ["fast", "quick", "quickly", "slow", "easy", "easily", "simple", "user-friendly", "intuitive",
         "properly", "appropriate", "appropriately", "robust", "efficient", "efficiently", "flexible",
         "seamless", "seamlessly", "etc", "as needed", "and so on", "nice", "good", "better",
         "reasonable", "some", "many", "several", "various"]
WORDS = re.compile(r"\b(" + "|".join(re.escape(w) for w in VAGUE) + r")\b", re.IGNORECASE)


def criteria(text: str) -> list[tuple[int, str]]:
    """The numbered items under '## Acceptance criteria', as (number, text)."""
    m = re.search(r"^## Acceptance criteria\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    if not m:
        return []
    return [(int(n), t.strip()) for n, t in re.findall(r"^(\d+)\.\s+(.+)$", m.group(1), re.M)]


def problems(ac: str) -> list[str]:
    """What stops one criterion being testable (empty list: it is fine)."""
    found = []
    low = ac.lower()
    if "todo" in low:
        found.append("still a TODO")
        return found
    if not re.search(r"\bwhen\b", low) or not re.search(r"\bthen\b", low):
        found.append("needs 'when ...' and 'then ...'")
    if not re.search(r"\d|`[^`]+`", ac):
        found.append("nothing to check: name a status code, a count or a `value`")
    for w in sorted({m.group(1).lower() for m in WORDS.finditer(ac)}):
        found.append(f"vague word: '{w}'")
    return found


def lint(text: str) -> tuple[list[tuple[int, str]], dict[int, list[str]]]:
    acs = criteria(text)
    return acs, {n: p for n, t in acs if (p := problems(t))}


def main(path: str) -> int:
    text = Path(path).read_text(encoding="utf-8")
    acs, bad = lint(text)
    if not acs:
        print("No '## Acceptance criteria' section with numbered criteria found.")
        return 1
    for n, t in acs:
        short = t if len(t) <= 70 else t[:67] + "..."
        if n in bad:
            print(f"AC-{n}  FIX  {short}")
            for p in bad[n]:
                print(f"         - {p}")
        else:
            print(f"AC-{n}  ok   {short}")
    print(f"\n{len(acs)} criteria, {len(bad)} to fix")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "docs/api-spec-v1.md"))
