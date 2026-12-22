# T3 · Change the status or estimate_hours of a ticket

- Goal: A client can change the status and/or estimate_hours of one ticket; an empty change is refused.
- Criteria: AC-6, AC-7
- Read first: docs/api-spec-v1.md (Endpoints, Error shape); src/app/api/store.py (update)
- Change: src/app/api/main.py
- Do not: let any other field change; change store.py or the spec
- Done when: uv run pytest tests/acceptance -k "ac6 or ac7" passes, and uv run pytest -q still passes
- Estimate: 30 minutes
- Depends on: T1
