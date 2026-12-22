# T1 · Get one ticket, and the error shape

- Goal: A client can read one ticket by its ID, and every error leaves the API in the spec's error shape.
- Criteria: AC-1, AC-2
- Read first: docs/api-spec-v1.md (Resource, Endpoints, Error shape); src/app/api/store.py
- Change: src/app/api/main.py
- Do not: change store.py or the spec; add endpoints, fields or packages the spec doesn't list
- Done when: uv run pytest tests/acceptance -k "ac1 or ac2" passes, and uv run pytest -q still passes
- Estimate: 40 minutes
- Depends on: nothing (the first task)
