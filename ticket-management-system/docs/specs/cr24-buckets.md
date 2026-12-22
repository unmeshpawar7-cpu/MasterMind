# Change request CR-24: split the 90+ bucket

Status: agreed · Owner: the ops lead (product owner) · Task: T7 · Code: src/app/aging

## Purpose

Ops chase very old tickets differently from old ones. Split 90+ into 91-120 and 120+ in every aging output.

## Behaviour

| Days since `opened_on` | Bucket |
| --- | --- |
| below 0 | `not yet` |
| 0 to 30 | `0-30` |
| 31 to 60 | `31-60` |
| 61 to 90 | `61-90` |
| 91 to 120 | `91-120` |
| 121 or more | `120+` |

## Acceptance criteria

1. When I build a report, then its labels are `not yet`, `0-30`, `31-60`, `61-90`, `91-120`, `120+`, in that order.
2. When a record is 91 or 120 days old, then it is in `91-120`; when it is 121 days old, then it is in `120+`.
3. When a record is -1, 0, 30, 31 or 90 days old, then it stays where it was before CR-24: `not yet`, `0-30`, `0-30`, `31-60`, `61-90`.
4. When I build the report for 2027-03-20 on the training data, then the counts are `[0, 0, 2, 13, 10, 5]`.
5. When the digest is built, then "Over 90 days" counts `91-120` and `120+` together (15 for 2027-03-20).
6. When I render the CSV, then the header is `as_of,not yet,0-30,31-60,61-90,91-120,120+`.

## Out of scope

- Changing the other buckets, the text layout or the digest's wording.
- Totals per bucket in the CSV.

## Open questions

- Does anyone outside this repository read the CSV by column position? The ops lead confirms before release.
