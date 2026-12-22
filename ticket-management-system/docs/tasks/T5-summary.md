# T5 · The summary endpoint: route, login and counts

- Goal: A logged-in user can GET /api/v1/tickets/summary and see the total and one count per status.
- Criteria: AC-1, AC-2, AC-5
- Read first: docs/specs/summary.md; docs/api-spec-v1.md (Error shape); src/app/api/main.py (create_app); src/app/api/security.py (require_role); src/app/api/store.py (list)
- Change: src/app/api/summary.py, src/app/api/main.py
- Do not: edit docs/ or tests/acceptance/; add fields, endpoints or packages the spec does not list; change the database code
- Done when: uv run pytest tests/acceptance/test_summary.py -k "ac1 or ac2 or ac5" -v passes, and uv run pytest -q still passes
- Estimate: 40 minutes
- Depends on: nothing (Modules 14–16 are merged)
