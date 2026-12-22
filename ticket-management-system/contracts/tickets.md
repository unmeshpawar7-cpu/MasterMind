# Data contract: tickets

Version 1.0 · effective 15 December 2026

## Parties

| Role | Who | Contact |
| --- | --- | --- |
| Producer | the helpdesk export job | Owner of the helpdesk platform |
| Consumer | the Ticket Management System (this repository) | The repository's maintainers |
| Contract owner | the Ticket Management System product owner, who approves changes | |

Each role is filled by a named person when the system is adopted; the roles, not the names, are what this
contract fixes.

## Delivery

- One CSV file per day, named tickets_batch_YYYY-MM-DD.csv, with a header row.
- Delivered by 08:30 for the previous day's changes.

## Schema

| Column | Type | Rules |
| --- | --- | --- |
| ticket_id | text | required; matches ^T-\d{3}$; unique in the batch |
| customer | text | required; 1 to 100 characters after trimming spaces |
| estimate_hours | number | required; 0 or more |
| opened_on | date | required; YYYY-MM-DD or DD/MM/YYYY; between 2026-01-01 and 2028-12-31 |
| status | text | required; one of new, in_progress, resolved (any letter case) |
| exported_at | date-time | required; when the producer exported the row |

## Quality thresholds (checked on every batch)

| Metric | Threshold |
| --- | --- |
| Rows in the batch | 25 or more |
| Completeness of each required column | 90% or more |
| Validity (rows that pass every rule) | 70% or more |
| Uniqueness of ticket_id | 100% |
| Freshness (newest exported_at) | no older than 24 hours |

## When rules are broken

- A row that breaks a rule goes to data/quarantine/ with the reason; the producer fixes it at source and re-sends it.
- If any threshold fails, the whole batch is stopped: nothing is loaded, and the consumer tells the producer the same day.

## Changing this contract

- Changes are proposed in writing at least one week ahead, with a new version number.
- Only backward-compatible changes (Module 7: expand, then contract) without a new major version.
