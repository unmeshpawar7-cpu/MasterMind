# Data contracts

The rules a ticket feed must meet before it reaches the ticket system, as the code applies them.
The agreed, human version of the contract (parties, delivery, change process) is
[contracts/tickets.md](contracts/tickets.md); this page adds how each rule is enforced and what the pipeline
records when one is broken. Operating the pipeline is covered in [PIPELINE_DOCUMENTATION.md](PIPELINE_DOCUMENTATION.md).

## 1. Accepted source formats

| Kind | Recognised by | Shape |
| --- | --- | --- |
| `csv` | a `.csv` file outside a `landing` folder | header row; columns below; extra columns are ignored |
| `json` | a `.json` file | a list of objects, or an object with an `items` list (a v1 API page) |
| `api` | a `.csv` file in a `landing` folder | what `app.pull` lands from `GET /api/v1/tickets`; uses `updated_at` |

Required columns: `ticket_id`, `customer`, `estimate_hours`, `opened_on`, `status`. The export time is
`exported_at` (files) or `updated_at` (API extracts); it is optional, but without it freshness cannot be measured.
A source without a required column fails in extract (`stages.read_source`).

## 2. Cleaning before the rules (`app.clean`, Module 9)

- Text is trimmed and inner runs of spaces collapse to one; `status` is lower-cased; an empty `ticket_id` is missing.
- Numbers lose currency signs, commas and units: `₹1,200.50` → 1200.5. Unreadable numbers become missing.
- Dates are read as `YYYY-MM-DD` or `DD/MM/YYYY`; anything else becomes missing.

The rejected row is stored as it arrived, not as cleaned.

## 3. Row rules: the contract (`app.contract.TicketRow`, Pydantic, Module 10)

| Field | Rule | Rule code when broken |
| --- | --- | --- |
| ticket_id | required; matches `^T-\d{3}$` | `contract:ticket_id` |
| customer | required; 1 to 100 characters | `contract:customer` |
| estimate_hours | required; a finite number, 0 or more | `contract:estimate_hours` |
| opened_on | required date between 2026-01-01 and 2028-12-31 | `contract:opened_on` |
| status | `new`, `in_progress` or `resolved` | `contract:status` |

The reason holds every broken field, for example `status: Input should be 'new', 'in_progress' or 'resolved'`;
the rule code names the first.

The ID pattern keeps feeds to `T-000`…`T-999`. Tickets raised in the app are numbered from `T-1000`, so a feed can
never overwrite them.

## 4. Duplicate rules (`stages.find_duplicates`)

| Rule code | When | Which row stays |
| --- | --- | --- |
| `exact_repeat` | every value equal to an earlier row | the first |
| `older_version` | same `ticket_id`, different values | the newest export time; on a tie, the later row |

Rows without an ID are not compared; the contract rejects each one.

## 5. Business rules (`stages.business_rules`)

Checked after the contract, against the ticket system itself. A row gets the first rule it breaks.

| Rule code | Rule | Why |
| --- | --- | --- |
| `closed_in_app` | a ticket whose status in the app is `closed` is not changed by a feed | the source has no `closed` status, so a feed could only reopen it by accident; reopen it in the app first |
| `estimate_too_large` | `estimate_hours` must fit the column (99,999.9 or less) | the contract has no upper limit, the database has |

## 6. Table rules and the quality gate (`app.contract.TicketTable` with Pandera, `app.dq`, Module 10)

The accepted rows together must pass `TicketTable` (unique IDs, types, ranges), and the batch metrics must meet
the thresholds. If anything fails the run is **blocked**: nothing is loaded, and the rejected rows are kept.

| Metric | How it is measured (after duplicates are set aside) | Strict (`--strict`, the contract) | Feed (default) |
| --- | --- | --- | --- |
| Row count | rows in the batch | 25 or more | 1 or more |
| Completeness | share of present values, per required column | 90% or more | 90% or more |
| Validity | rows passing the row contract ÷ rows | 70% or more | 70% or more |
| Uniqueness | distinct IDs ÷ rows (a missing ID lowers it) | 100% | 100% |
| Freshness | hours from the newest export time to `--as-of` (default: now) | 24 h or less; unknown fails | not gated |

The contract's thresholds were written for the daily batch. Incremental files and API extracts are small and are
often replayed later, so by default row count and freshness are measured and shown but not gated; `--strict`
applies the contract exactly.

## 7. How accepted rows are stored (`etl.store`)

- **Customers**: a name that matches a stored customer once case, punctuation and company suffixes (`Ltd`, `Pvt`,
  `Inc`…) are ignored uses the stored spelling (`reconcile.normalise_name`, Module 8); otherwise a new customer
  is added.
- **Estimates** are rounded to the column's one decimal.
- **Only the four feed fields change** (`customer`, `estimate_hours`, `opened_on`, `status`). Title, description,
  priority, category, people and notes belong to the app and are never touched by a feed.
- **History**: a new ticket gets an `imported` entry naming the run; each changed field gets an `updated` (or
  `status_changed`) entry with the old and new value. The actor is empty, which the UI shows as "System".
