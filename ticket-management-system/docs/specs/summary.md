# Feature spec: the tickets summary

Status: agreed after review · Owner: the squad · Tasks: T5, T6 · Part of API version 1 (an added endpoint)

## Purpose

The team lead wants one call that says how many tickets there are in each status, their total estimate_hours, and which ones need attention, for the dashboard in the UI.

## Endpoint

| Method and path | Who | Success | Errors |
| --- | --- | --- | --- |
| GET /api/v1/tickets/summary | viewer or clerk | 200 | 401 not logged in |

The path must reach this endpoint, not GET /api/v1/tickets/{id} with the ID "summary".

## Response

| Field | Type | Meaning |
| --- | --- | --- |
| `total` | integer | How many tickets there are |
| `by_status` | object | One key per status (`new`, `in_progress`, `resolved`) with its count; 0 when there are none |
| `total_estimate_hours` | number | The sum of `estimate_hours` over all tickets, rounded to 2 decimals |
| `attention` | list of strings | The IDs with status `new`, sorted by ID |

No other fields. Errors use the error shape in docs/api-spec-v1.md.

## Acceptance criteria

1. Given the 30 tickets in the training data, when a logged-in viewer GETs /api/v1/tickets/summary, then I get 200 and `total` 30.
2. When I GET the summary, then `by_status` has exactly the keys `new`, `in_progress`, `resolved`, its counts add up to `total`, and a status with no tickets shows 0.
3. When I GET the summary, then `total_estimate_hours` is the sum of every `estimate_hours`, rounded to 2 decimals (679.6 for the training data).
4. When I GET the summary, then `attention` lists the IDs with status `new`, sorted by ID (13 IDs for the training data).
5. When I GET the summary without a token, then I get 401 with error code `unauthorized`.
6. Given a clerk changes the status of T-101 to `new`, when I GET the summary, then `by_status` shows the change.

## Out of scope

- Filters (by status, by date) and grouping by `customer`: the dashboard does not need them yet.
- Caching: the summary is computed on every call; 30 to a few thousand rows is fine.
- Totals per status.

## Open questions

- Should `attention` also include records due soon? Ask the product owner before the UI dashboard (assumed: status only).

## Changes after review

- AC-2: added "a status with no tickets shows 0". The first pull request built `by_status` from the rows, so a missing status disappeared (review finding F3).
- Endpoint: added the sentence on the path. The first pull request registered the route after GET /{id}, so /summary answered 404 (finding F1).
- Response: added "No other fields". The first pull request added `generated_at` (finding F5).
- AC-2 on this repository's data: version 2 (`/api/v2`) added the statuses `pending` and `closed`, so on a live database the three counts did not add up to `total` (32 tickets, counts summing to 31). Spec gap, not an agent mistake: version 1 never said what to do with them. Decision: `pending` counts as `in_progress` (still being worked on) and `closed` as `resolved` (done); the keys stay the same three. Proved by tests/test_summary_v2_statuses.py.
