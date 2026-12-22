"""Lint Alembic migrations for zero-downtime releases (Module 29): expand first, contract later.

Run:  uv run python tools/migration_lint.py                 (the newest migration)
      uv run python tools/migration_lint.py migrations/versions/x.py ...
While a release rolls out, the old version and the new version run against the same database, so a migration
must not break the old code. Unsafe in one step: renaming or dropping a column or table the old code uses,
changing a column's type, adding a NOT NULL column without a default. A contract step (dropping what no
version uses any more) is fine in a later release: mark it with a line  # contract: <why it is safe now>.
"""
import re
import sys
from pathlib import Path

def calls(body: str) -> list[tuple[str, str]]:
    """Every op.<name>(...) call in the text, with its arguments (brackets balanced)."""
    out = []
    for m in re.finditer(r"op\.(\w+)\(", body):
        depth, i = 1, m.end()
        while i < len(body) and depth:
            depth += {"(": 1, ")": -1}.get(body[i], 0)
            i += 1
        out.append((m.group(1), re.sub(r"\s+", " ", body[m.end():i - 1])))
    return out


def upgrade_body(text: str) -> str:
    m = re.search(r"def upgrade\(\)[^:]*:(.*?)(?=\ndef |\Z)", text, re.S)
    return m.group(1) if m else ""


def problems(text: str) -> list[str]:
    body = upgrade_body(text)
    contract = "# contract:" in body
    found = []
    for name, args in calls(body):
        if name == "alter_column" and "new_column_name" in args:
            found.append("renames a column: the old version still uses the old name (add a new column, copy, switch, drop later)")
        if name == "alter_column" and re.search(r"type_\s*=", args):
            found.append("changes a column's type in place: add a new column of the new type and backfill")
        if name == "alter_column" and re.search(r"nullable\s*=\s*False", args):
            found.append("makes a column NOT NULL: only after every row has a value and every version writes one")
        if name == "add_column" and re.search(r"nullable\s*=\s*False", args) and "server_default" not in args:
            found.append("adds a NOT NULL column without a default: existing rows and the old version's inserts fail")
        if name == "rename_table":
            found.append("renames a table: the old version still uses the old name")
        if name in ("drop_column", "drop_table") and not contract:
            found.append(f"{name.replace('_', 's a ')}: only as a contract step, after no running version uses it (# contract: why)")
    if not calls(body) and "execute" not in body:
        found.append("upgrade() does nothing yet")
    return found


def main() -> int:
    files = [Path(p) for p in sys.argv[1:]] or [max(Path("migrations/versions").glob("*.py"), key=lambda p: p.name)]
    bad = 0
    for f in files:
        found = problems(f.read_text(encoding="utf-8"))
        print(f"{'FIX' if found else 'ok '}  {f.name}")
        for p in found:
            print(f"       - {p}")
        bad += bool(found)
    print(f"\n{len(files)} migration(s), {bad} to fix")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
