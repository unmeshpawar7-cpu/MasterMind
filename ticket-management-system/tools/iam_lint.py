"""Lint an IAM policy (AWS JSON format) for least privilege.

Run:  uv run python tools/iam_lint.py deploy/iam/api-runtime-policy.json
Each statement needs a Sid, explicit actions (no "*" or "service:*"), no iam: actions,
and resources narrower than "*". NotAction and NotResource are refused.
"""
import json
import sys


def as_list(x):
    return x if isinstance(x, list) else [x]


def problems(statement: dict) -> list[str]:
    found = []
    if not statement.get("Sid"):
        found.append("give it a Sid (a short name that says what it is for)")
    if "NotAction" in statement or "NotResource" in statement:
        found.append("NotAction / NotResource allow everything else: list what is allowed instead")
    for action in as_list(statement.get("Action", [])):
        if action == "*" or action.endswith(":*"):
            found.append(f"action {action!r} allows every action: list the ones the app calls")
        elif action.lower().startswith("iam:"):
            found.append(f"action {action!r} can change permissions: the app never needs it")
    for resource in as_list(statement.get("Resource", [])):
        if resource == "*":
            found.append("resource '*' means every resource in the account: name the app's own")
    if not statement.get("Action"):
        found.append("no Action")
    if not statement.get("Resource"):
        found.append("no Resource")
    return found


def lint(policy: dict) -> tuple[int, int]:
    statements = as_list(policy.get("Statement", []))
    bad = 0
    for i, st in enumerate(statements, 1):
        found = problems(st)
        name = st.get("Sid") or f"statement {i}"
        print(f"{'FIX' if found else 'ok '}  {name}")
        for p in found:
            print(f"       - {p}")
        bad += bool(found)
    return len(statements), bad


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "deploy/iam/api-runtime-policy.json"
    n, bad = lint(json.load(open(path, encoding="utf-8")))
    print(f"\n{n} statement(s), {bad} to fix")
    sys.exit(1 if bad or n == 0 else 0)
