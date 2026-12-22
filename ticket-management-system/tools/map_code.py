"""Map unfamiliar Python code: what is where, what imports what, and who calls a function.

Run from the repository root:
    uv run python tools/map_code.py src/app/aging                    # modules, functions (with line numbers), imports
    uv run python tools/map_code.py src/app --callers build          # every call to build(...), with file:line
    uv run python tools/map_code.py src/app --uses app.aging         # every module that imports app.aging

Read-only: it parses the files, it never runs or changes them.
"""
import ast
import sys
from pathlib import Path


def files(root: Path) -> list[Path]:
    return sorted(p for p in ([root] if root.is_file() else root.rglob("*.py")) if "__pycache__" not in p.parts)


def imports(tree: ast.Module) -> list[str]:
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            found += [f"{node.module}.{a.name}" for a in node.names]
    return found


def outline(root: Path) -> None:
    for path in files(root):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        lines = len(path.read_text(encoding="utf-8").splitlines())
        print(f"{path}  ({lines} lines)")
        own = [i for i in imports(tree) if i.startswith("app.")]
        if own:
            print("  imports: " + ", ".join(own))
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                args = ", ".join(a.arg for a in node.args.args) if isinstance(node, ast.FunctionDef) else ""
                kind = "def" if isinstance(node, ast.FunctionDef) else "class"
                print(f"  {node.lineno:>4}  {kind} {node.name}({args})")
            elif isinstance(node, ast.Assign) and all(isinstance(t, ast.Name) for t in node.targets):
                print(f"  {node.lineno:>4}  {', '.join(t.id for t in node.targets)} = ...")
        print()


def callers(root: Path, name: str) -> None:
    hits = 0
    for path in files(root):
        text = path.read_text(encoding="utf-8").splitlines()
        for node in ast.walk(ast.parse("\n".join(text))):
            if isinstance(node, ast.Call):
                f = node.func
                called = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else None
                if called == name:
                    hits += 1
                    print(f"{path}:{node.lineno}  {text[node.lineno - 1].strip()}")
    print(f"\n{hits} call(s) to {name}()")


def uses(root: Path, module: str) -> None:
    hits = 0
    for path in files(root):
        found = [i for i in imports(ast.parse(path.read_text(encoding="utf-8"))) if i == module or i.startswith(module + ".")]
        if found:
            hits += 1
            print(f"{path}: {', '.join(sorted(set(found)))}")
    print(f"\n{hits} module(s) import {module}")


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        sys.exit(2)
    root = Path(args[0])
    if "--callers" in args:
        callers(root, args[args.index("--callers") + 1])
    elif "--uses" in args:
        uses(root, args[args.index("--uses") + 1])
    else:
        outline(root)
