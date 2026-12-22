"""Pack one task into a single prompt for a coding agent (Devin, Claude Code, Codex, ...).

Run from the repository root:
    uv run python tools/pack_task.py docs/tasks/T2-create.md > task-prompt.md
    uv run python tools/pack_task.py docs/tasks/T5-summary.md --spec docs/specs/summary.md > task-prompt.md

The prompt holds: the task, the acceptance criteria it names (copied from the spec), the contract
(endpoints and error shape), and AGENTS.md. Paste it into the agent, or attach the file.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from spec_lint import criteria  # noqa: E402

API_SPEC = Path("docs/api-spec-v1.md")
AGENTS = Path("AGENTS.md")


def section(text: str, title: str) -> str:
    m = re.search(rf"^## {re.escape(title)}[^\n]*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    return m.group(1).strip() if m else "(missing from the spec)"


def main(task_path: str, spec_path: str = str(API_SPEC)) -> int:
    task = Path(task_path).read_text(encoding="utf-8").strip()
    spec = Path(spec_path).read_text(encoding="utf-8")
    title = task.splitlines()[0].lstrip("# ").strip()
    wanted = {int(n) for n in re.findall(r"AC-(\d+)", task)}
    acs = [f"{n}. {t}" for n, t in criteria(spec) if n in wanted]
    if Path(spec_path) == API_SPEC:
        contract = (section(spec, "Resource") + "\n\n" + section(spec, "Endpoints") + "\n\nErrors:\n\n"
                    + section(spec, "Error shape"))
    else:  # a feature spec: give the whole spec, and the API's error shape
        contract = spec.strip()
        if API_SPEC.exists():
            contract += "\n\nErrors (from docs/api-spec-v1.md):\n\n" + section(API_SPEC.read_text(encoding="utf-8"), "Error shape")
    parts = [
        f"# Task for a coding agent: {title}",
        "Work in this repository. Do only this task, on its own branch, and open one pull request.",
        "## The task\n\n" + task,
        f"## The acceptance criteria it must meet (from {spec_path})\n\n" + "\n".join(acs),
        f"## The contract (from {spec_path})\n\n" + contract,
        "## How to work in this repository (AGENTS.md)\n\n" + AGENTS.read_text(encoding="utf-8").strip(),
        "## Before you write any code\n\nList your plan and any questions or assumptions. "
        "If the spec and this task disagree, stop and ask. Never edit the spec or tests/acceptance/ to make a test pass.",
    ]
    prompt = "\n\n".join(parts) + "\n"
    print(prompt)
    print(f"packed {title.split(' ')[0]}: {len(acs)} criteria, {len(prompt.split())} words", file=sys.stderr)
    return 0


if __name__ == "__main__":
    args = sys.argv[1:]
    spec_arg = str(API_SPEC)
    if "--spec" in args:
        i = args.index("--spec")
        spec_arg = args[i + 1] if i + 1 < len(args) else ""
        args = args[:i] + args[i + 2:]
    if len(args) != 1 or not spec_arg:
        print("usage: python tools/pack_task.py docs/tasks/<task>.md [--spec docs/specs/<feature>.md]", file=sys.stderr)
        sys.exit(2)
    sys.exit(main(args[0], spec_arg))
