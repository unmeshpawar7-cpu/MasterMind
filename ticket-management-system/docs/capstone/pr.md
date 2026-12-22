# Pull request record

## Summary

CR-31 · Do not contact: batch.run() skips rows whose name, without capitals and spaces, is in config/no_contact.txt (src/app/notices/batch.py).

## Criteria met

- AC-1: test_ac1_... in tests/capstone/test_acceptance.py
- AC-2: test_ac2_... in tests/capstone/test_acceptance.py
- AC-3: test_ac3_... in tests/capstone/test_acceptance.py
- AC-4: test_ac4_... in tests/capstone/test_acceptance.py

## Tests

- uv run pytest tests/capstone -v: 6 passed in 0.01s
- uv run pytest -q: 25 passed in 0.04s

## Golden differences

- none: config/no_contact.txt does not exist in the repository, so the notices are unchanged (the tests write and remove it).

## AI use

- Agent: Devin (Ask Devin for discovery, then one session for the change). Fallback: Claude Code.
- It wrote the first version of the change; I wrote the spec and the tests myself.
- I checked: every file it touched against my notes' Touches list, the test run, and each golden difference.

## Risks and rollback

- Names compared exactly would miss "zen office " in the file (capitals, spaces).
- Rollback: revert this pull request; no data or schema changes.
