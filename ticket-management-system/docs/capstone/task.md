# T9 · Do not contact

- Goal: batch.run() skips rows whose name, without capitals and spaces, is in config/no_contact.txt (src/app/notices/batch.py).
- Criteria: AC-1, AC-2, AC-3, AC-4
- Read first: docs/capstone/spec.md; docs/capstone/notes.md; src/app/notices/
- Change: src/app/notices/batch.py
- Do not: edit tests/capstone or re-record golden files; change anything the spec does not ask for
- Done when: uv run pytest tests/capstone/test_acceptance.py -v passes, and the golden differences are only the expected ones
- Estimate: 20 minutes
- Depends on: nothing
