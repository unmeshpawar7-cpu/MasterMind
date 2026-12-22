# T6 · The summary: total estimate_hours, attention list, live counts

- Goal: The summary also gives the total estimate_hours and the IDs that need attention, always from the current data.
- Criteria: AC-3, AC-4, AC-6
- Read first: docs/specs/summary.md (Response); src/app/api/summary.py (from T5); src/app/models.py (ATTENTION_STATUS)
- Change: src/app/api/summary.py
- Do not: cache the summary; edit docs/ or tests/acceptance/; add fields the spec does not list
- Done when: uv run pytest tests/acceptance/test_summary.py -v passes (all criteria), and uv run pytest -q still passes
- Estimate: 30 minutes
- Depends on: T5
