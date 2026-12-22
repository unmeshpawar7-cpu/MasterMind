"""Query JSON log lines: filter, count, show. A small stand-in for a cloud log search.

Examples:
  uv run python tools/logq.py incidents/incident-13.jsonl --count status
  uv run python tools/logq.py incidents/incident-13.jsonl --where status=500 --count route
  uv run python tools/logq.py incidents/incident-13.jsonl --since 10:40 --until 10:45 --show ts,level,msg,route,status
  uv run python tools/logq.py incidents/incident-13.jsonl --where level=ERROR --where exc~Privilege --show request_id,exc --limit 3
  docker compose logs --no-log-prefix api | uv run python tools/logq.py - --count route
--where key=value matches exactly; key~text matches part of the value. Times are HH:MM (UTC) of the ts field.
"""
import argparse
import json
import sys
from collections import Counter


def matches(line: dict, conds: list[str]) -> bool:
    for c in conds:
        if "~" in c and ("=" not in c or c.index("~") < c.index("=")):
            k, v = c.split("~", 1)
            if v.lower() not in str(line.get(k, "")).lower():
                return False
        else:
            k, v = c.split("=", 1)
            if str(line.get(k, "")) != v:
                return False
    return True


def main() -> int:
    p = argparse.ArgumentParser(description="Query JSON log lines")
    p.add_argument("file", help="a .jsonl file, or - for standard input")
    p.add_argument("--where", action="append", default=[], help="key=value or key~text (repeatable)")
    p.add_argument("--since", help="HH:MM")
    p.add_argument("--until", help="HH:MM (exclusive)")
    p.add_argument("--count", help="count lines by this field")
    p.add_argument("--show", default="ts,level,msg,route,status,request_id", help="fields to print")
    p.add_argument("--limit", type=int, default=20)
    a = p.parse_args()
    src = sys.stdin if a.file == "-" else open(a.file, encoding="utf-8")
    lines = []
    for raw in src:
        raw = raw.strip()
        if not raw.startswith("{"):
            continue
        line = json.loads(raw)
        hhmm = str(line.get("ts", ""))[11:16]
        if (a.since and hhmm < a.since) or (a.until and hhmm >= a.until) or not matches(line, a.where):
            continue
        lines.append(line)
    if a.count:
        for value, n in Counter(str(l.get(a.count, "-")) for l in lines).most_common():
            print(f"{n:6}  {value}")
    else:
        fields = a.show.split(",")
        for line in lines[: a.limit]:
            print("  ".join(str(line.get(f, "-")) for f in fields))
        if len(lines) > a.limit:
            print(f"... {len(lines) - a.limit} more (use --limit)")
    print(f"{len(lines)} line(s)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
