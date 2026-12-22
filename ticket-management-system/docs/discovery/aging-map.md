# Discovery map: src/app/aging

- Explored with: Ask Devin (read-only questions), then every claim checked by reading the file
- Checked by: the Navigator and the Tester

## Purpose

Counts the tickets by how many days have passed since `opened_on`, in buckets, and prints a text or CSV report, or a weekly mail digest for the ops lead.

## Entry points

- `uv run python -m app.aging.cli` (src/app/aging/cli.py:8) with --today, --format text|csv, --digest
- core.build() (src/app/aging/core.py:37) is the function everything else depends on

## Main flow

1. cli.main parses the arguments and calls core.build(today=...)
2. build loads the rows (core.load, cached in util.CACHE), works out days = today − `opened_on`, and puts each row in a bucket by index (core.bucket, src/app/aging/core.py:25)
3. The report is a dict of parallel lists: labels, counts, totals, ids
4. render_text, render_csv or digest_mail.digest turn it into text on standard output

## Data in and out

- In: data/tickets_db.csv; dates as YYYY-MM-DD, and DD/MM/YYYY is also accepted (src/app/aging/util.py:6)
- Out: text on standard output; nothing is written to files or the database

## Surprises

- The digest reads `counts[4]` and `ids[4]`: the over-90 bucket by position (src/app/aging/digest_mail.py:5). The "DO NOT CHANGE bucket order" comment is the only warning.
- "90+" means 91 days or more: bucket() puts exactly 90 in "61-90" (src/app/aging/core.py:32).
- bucket() returns an index, not a label.
- build() uses date.today() when no date is given, so the output changes every day.
- load() keeps the rows in util.CACHE for the life of the process: a long-running process never sees new data.
- html.py's render_html is never called (dead code).
- The digest's comment says "oldest first", but the IDs are sorted by ID.

## Open questions

- Does anyone outside this repository read the CSV columns by position? Ask the ops lead.
- Can html.py be deleted? Ask whoever owned the old dashboard.
