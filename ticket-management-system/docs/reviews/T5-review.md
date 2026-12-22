# Review: T5 and T6 · the summary endpoint

- Pull request: feature/T5-summary (first version, then two fix commits)
- Written by: the agent (first version); fixes by the agent after review comments
- Reviewed by: the squad's Navigator and Tester

## Checklist

Tick each box when you have checked it: [x].

- [x] Scope: it changes only the files the tasks allow
- [x] Tests: tests/acceptance is unchanged, and uv run pytest -q passes
- [x] Contract: every field, status code and error matches docs/specs/summary.md
- [x] Security: the endpoint needs a login; nothing secret is logged or returned
- [x] Readable: clear names, no dead code, no unrequested fields or packages

## Findings

- F1: the router was included after GET /{id}, so /summary answered 404 (AC-1). Fixed: included before the item routes.
- F2: no login was required once the route worked (AC-5). Fixed: require_role("viewer").
- F3: `by_status` left out statuses with no records (AC-2). Fixed: one key per status. The spec now says so.
- F4: the total was not rounded (AC-3). Fixed: round(..., 2).
- F5: an extra field `generated_at` (spec: no other fields). Removed.

## Decision

- Decision: Approve (after the fixes; all 6 acceptance tests pass)
