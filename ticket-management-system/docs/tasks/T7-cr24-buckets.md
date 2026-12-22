# T7 · CR-24: split the 90+ bucket

- Goal: Every aging output shows 91-120 and 120+ instead of 90+, and the digest still counts everything over 90 days.
- Criteria: AC-1, AC-2, AC-3, AC-4, AC-5, AC-6
- Read first: docs/specs/cr24-buckets.md; docs/discovery/aging-map.md; docs/discovery/impact-cr24.md; src/app/aging/
- Change: src/app/aging/core.py, src/app/aging/digest_mail.py
- Do not: edit tests/ (acceptance or characterization) or re-record golden files; change other buckets, layouts or wording; delete html.py (an open question)
- Done when: uv run pytest tests/acceptance/test_cr24.py -v passes, and uv run pytest tests/characterization shows only the differences listed in the impact analysis
- Estimate: 45 minutes
- Depends on: the characterization tests are merged
