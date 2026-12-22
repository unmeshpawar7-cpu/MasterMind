# Impact analysis: CR-24 (split 90+ into 91-120 and 120+)

## Change request

Ops wants the 90+ bucket split into 91-120 and 120+ in every output. Spec: docs/specs/cr24-buckets.md.

## Touches

- src/app/aging/core.py: BUCKETS and bucket()
- src/app/aging/digest_mail.py: digest() reads the buckets by position

## Callers

- src/app/aging/cli.py: calls core.build(), core.render_text(), core.render_csv() and digest_mail.digest()
- src/app/aging/digest_mail.py: reads the report's lists by position (counts[4], ids[4])
- src/app/aging/html.py: loops over the labels; never called (dead code), unaffected
- Nothing outside src/app/aging imports app.aging (map_code --uses app.aging)

## Outputs that change

- Text report: the 90+ line becomes two lines
- CSV: one more column, and a new header (anyone reading columns by position breaks)
- Digest: must still count everything over 90 days

## Risks

- The digest silently reports only 91-120 if it keeps reading index 4.
- Someone outside this repository may read the CSV by column position (open question).
- Boundary drift: 90 must stay in 61-90, and 120 must be in 91-120.

## Tests to add first

- Golden text report, CSV and digest for a fixed date (tests/characterization)
- Bucket edges: -1, 0, 30, 31, 90 and 91

## After the change

- report.txt: the 90+ line became the 91-120 and 120+ lines; the counts add up to the old 90+ line. Expected.
- report.csv: the header gained a column and the 90+ count was split. Expected.
- digest.txt: unchanged. Expected: the digest now adds 91-120 and 120+, so "Over 90 days" is the same as before.
