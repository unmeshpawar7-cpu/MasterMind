"""Lint alert rules (Prometheus rule format): alert on symptoms, with rates, a duration and a runbook.

Run:  uv run python tools/alert_lint.py deploy/observability/alerts.yml
"""
import re
import sys

import yaml

COUNTERS = ("http_requests_total", "_count", "_sum", "_bucket")


def problems(rule: dict) -> list[str]:
    found = []
    expr = str(rule.get("expr", ""))
    if not re.fullmatch(r"[A-Z][A-Za-z0-9]+", str(rule.get("alert", ""))):
        found.append("name it in CamelCase, after the symptom (HighErrorRate)")
    if not expr:
        found.append("no expr")
    elif any(c in expr for c in COUNTERS) and not re.search(r"\b(rate|irate|increase)\(", expr):
        found.append("a counter only ever grows: compare its rate(...[5m]), not its total")
    if not re.fullmatch(r"\d+[smh]", str(rule.get("for", ""))) or str(rule.get("for")) in ("0s", "0m"):
        found.append("add for: (e.g. 5m), so one bad scrape does not wake anyone")
    severity = (rule.get("labels") or {}).get("severity")
    if severity not in ("page", "ticket"):
        found.append("labels.severity must be page (wake someone) or ticket (next working day)")
    notes = rule.get("annotations") or {}
    if not notes.get("summary"):
        found.append("annotations.summary: one sentence a person woken at 3 a.m. understands")
    if not notes.get("runbook_url"):
        found.append("annotations.runbook_url: where the first steps are written")
    if severity == "page" and re.search(r"cpu|memory|disk", expr, re.I):
        found.append("page on what users feel (errors, latency), not on causes such as CPU")
    return found


def lint(doc: dict) -> tuple[list[dict], int]:
    rules = [r for g in (doc or {}).get("groups", []) for r in g.get("rules", [])]
    bad = 0
    for r in rules:
        found = problems(r)
        print(f"{'FIX' if found else 'ok '}  {r.get('alert', '?')}")
        for p in found:
            print(f"       - {p}")
        bad += bool(found)
    exprs = " ".join(str(r.get("expr", "")) for r in rules)
    if not re.search(r"http_requests_total\{[^}]*status=~?\"5", exprs):
        print("FIX  (missing) an alert on the share of 5xx responses")
        bad += 1
    if "histogram_quantile" not in exprs or "http_request_duration_seconds_bucket" not in exprs:
        print("FIX  (missing) an alert on latency: histogram_quantile over http_request_duration_seconds_bucket")
        bad += 1
    return rules, bad


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "deploy/observability/alerts.yml"
    rules, bad = lint(yaml.safe_load(open(path, encoding="utf-8")))
    print(f"\n{len(rules)} rule(s), {bad} to fix")
    sys.exit(1 if bad else 0)
