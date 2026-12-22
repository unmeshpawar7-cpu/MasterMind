# Discovery and impact notes

## Discovery

- batch.run() builds the notices: rules.due() picks the records, letters.render() writes each letter (src/app/notices/batch.py:6).
- rules.LEVELS sets the levels by age: 60 days second reminder, 90 final (src/app/notices/rules.py:4).
- Records with status `resolved` never get notices (src/app/notices/rules.py:2).
- The letter titles are in letters.TITLES (src/app/notices/letters.py:1); summary() counts levels by position (src/app/notices/batch.py:18).
- The command line writes files to outbox/ unless --dry-run is given (src/app/notices/cli.py:13).

## Touches

- src/app/notices/batch.py: run() filters out listed names; a new no_contact() reads the file

## Callers

- src/app/notices/cli.py:13 calls batch.run(); the golden test calls batch.run() too
- summary() and write_outbox() take run()'s result, so they follow automatically

## Risks

- Names compared exactly would miss "zen office " in the file (capitals, spaces).
- A missing file must not crash the run or skip anyone.
- Filtering in rules.due() instead would also change any future caller of due(): batch.run() is the narrower place.
