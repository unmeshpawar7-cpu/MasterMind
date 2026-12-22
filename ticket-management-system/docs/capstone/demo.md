# Demo plan (3 minutes)

- Time: 3

## Before

- uv run python -m app.notices.cli --today 2027-03-20 --dry-run: the summary line before the change.

## The change

- batch.run() skips rows whose name, without capitals and spaces, is in config/no_contact.txt (src/app/notices/batch.py).

## Proof

- uv run pytest tests/capstone -v: every criterion passes.
- Surprise: The tests must put the file back afterwards: a left-over file changed the golden test's output.
