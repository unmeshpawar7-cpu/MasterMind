# T4 · List tickets: pages and a status filter

- Goal: A client can read the tickets a page at a time, sorted by ID, optionally only one status.
- Criteria: AC-8, AC-9, AC-10
- Read first: docs/api-spec-v1.md (Endpoints, acceptance criteria 8–10); src/app/api/store.py (list)
- Change: src/app/api/main.py
- Do not: load every row into the response; change the default page size of 10
- Done when: uv run pytest tests/acceptance -k "ac8 or ac9 or ac10" passes, and uv run pytest -q still passes
- Estimate: 45 minutes
- Depends on: T1
