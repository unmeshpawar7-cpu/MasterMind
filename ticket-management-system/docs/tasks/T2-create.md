# T2 · Create a ticket

- Goal: A client can create a ticket; duplicates and broken rules are refused with the right error.
- Criteria: AC-3, AC-4, AC-5
- Read first: docs/api-spec-v1.md (Resource, Endpoints, Error shape); src/app/contract.py for the field rules
- Change: src/app/api/main.py
- Do not: change store.py or the spec; accept fields the spec doesn't list
- Done when: uv run pytest tests/acceptance -k "ac3 or ac4 or ac5" passes, and uv run pytest -q still passes
- Estimate: 45 minutes
- Depends on: T1
