# API documentation

The API is built with FastAPI. While the server runs, the live OpenAPI contract is at
`http://127.0.0.1:8000/docs` (interactive; use **Authorize** to sign in) and `/openapi.json`.

**Testing with Swagger (`/docs`)**: the page opens with a short guide and, outside production, the development
accounts. Select **Authorize**, sign in, then pick any endpoint and select **Execute**. Every v2 request body
comes with a working example, the sign-in survives a page reload, and the filter box finds endpoints by path or
group. `/redoc` shows the same contract for reading; import `/openapi.json` into Postman or another client.
The guide, groups and settings are in `src/app/api/openapi_docs.py`. With `APP_ENV=prod`, `/docs`, `/redoc`
and `/openapi.json` are turned off (404) unless `API_DOCS=true`.

| Base path | Purpose |
| --- | --- |
| `/api/v2` | Ticket management: accounts, tickets, comments, categories, dashboards, activity |
| `/api/v1/tickets` | The course contract from Modules 14 and 15, unchanged ([api-spec-v1.md](api-spec-v1.md)) |
| `/token` | OAuth2 password login (form fields), used by `/docs` |
| `/health` | Liveness: `{"status": "ok"}` while the process answers |
| `/health/ready` | Readiness: `{"status": "ok", "database": "ok"}`, or 503 `{"status": "unavailable", "database": "unreachable"}` |
| `/` and `/app/` | The web UI |

## 1. Conventions

**Authentication.** Every endpoint except `/health`, `/token`, `/api/v2/auth/login` and
`/api/v2/auth/register` needs a bearer token:

```
Authorization: Bearer <access_token>
```

Tokens are HS256 JWTs carrying exactly `sub`, `role`, `iat` and `exp`, and they last `TOKEN_MINUTES`
(30 by default). A token stops working when it expires, when the user logs out or changes their
password, or when an admin changes the user's role, deactivates them or resets their password.

**Roles** form a ladder; each role can do everything the roles below it can.

| Role | Shown as | Can |
| --- | --- | --- |
| `user` | Requester | Raise tickets; see, edit (title, description, category, priority) and comment on **their own** tickets |
| `viewer` | Viewer | Also read every ticket and the full dashboard |
| `clerk` | Support agent | Also change any ticket (status, assignee, customer, estimate, opened date, notes), assign, comment on any ticket, use API v1 writes |
| `admin` | Admin | Also delete tickets, manage users and categories, see the admin overview and activity monitor |

**Errors** always have one shape (Module 14). `details` appears only for validation errors:

```json
{"error": {"code": "validation_error", "message": "The request is not valid",
           "details": [{"field": "body.title", "problem": "String should have at least 3 characters"}]}}
```

| Status | code | When |
| --- | --- | --- |
| 400 | `bad_request` | A valid body that makes no sense (nothing to change, wrong current password, unknown assignee) |
| 401 | `unauthorized` | No token, or a token that is invalid, expired or revoked; also a wrong username or password. Comes with `WWW-Authenticate: Bearer` |
| 403 | `forbidden` | Signed in, but the role or ownership does not allow it |
| 404 | `not_found` | No such resource, **or** a ticket the caller may not see (no hint either way) |
| 409 | `conflict` | Duplicate username, email, category or ticket ID, also when two requests arrive together; a category in use; locking yourself out |
| 413 | `payload_too_large` | The request body is over `MAX_BODY_BYTES` (1 MiB by default), declared or streamed |
| 422 | `validation_error` | The body or query does not match the schema (unknown fields are refused), or holds a value the database cannot store, such as a NUL character |
| 429 | `too_many_requests` | Too many wrong passwords for that username, at sign-in or when changing the password; see `Retry-After` |
| 500 | `internal_error` | Unexpected failure; the message carries the request ID, never internal details |

**Paging.** Lists take `limit` (1–100) and `offset` (≥ 0) and answer
`{"items": [...], "total": n, "limit": l, "offset": o, "next_offset": o+l or null}`.

**Headers.** Every response carries `X-Request-ID` (sent back if the client provided one),
`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY` and `Referrer-Policy: no-referrer`.
API responses carry `Cache-Control: no-store`. Created resources answer `201` with a `Location` header.

**Times** are ISO 8601 in UTC (`2026-12-18T07:05:25+00:00`); `opened_on` is a date (`2026-12-18`).

## 2. Authentication and profile: `/api/v2/auth`

| Method and path | Role | Body | Answer |
| --- | --- | --- | --- |
| `POST /auth/register` | none | `username`, `email`, `full_name`, `password` | 201 `Token` (the new account is a `user`). 403 if `ALLOW_REGISTRATION=false`; 409 if the username or email is taken |
| `POST /auth/login` | none | `username`, `password` | 200 `Token`; 401 wrong credentials; 403 deactivated; 429 too many failures |
| `POST /auth/logout` | user | none | 204; every token issued so far stops working |
| `GET /auth/me` | user | none | 200 `User` |
| `PATCH /auth/me` | user | `full_name?`, `email?` (null clears it) | 200 `User`; 409 email taken |
| `POST /auth/me/password` | user | `current_password`, `new_password` | 200 `Token` (fresh token; other sessions end); 400 wrong current password |

Rules: `username` 3–30 characters, `^[a-z0-9][a-z0-9_.-]{2,29}$` (lowercased). `email` a valid address
(lowercased). `password` 8–128 characters with at least one letter and one digit. `full_name` 2–100
characters: letters in any language, spaces, apostrophes, hyphens and full stops, starting with a letter;
runs of spaces are stored as one (`"  Jane   Doe "` → `"Jane Doe"`). The same rule applies to `PATCH /auth/me`
and to the admin's `POST /users` and `PATCH /users/{id}`. The web app greets people by the name `GET /auth/me`
returns, so a rename shows on their dashboard without signing in again.

```bash
curl -s -X POST http://127.0.0.1:8000/api/v2/auth/login \
     -H "Content-Type: application/json" -d '{"username": "cleo", "password": "cleo-pass-1"}'
```

```json
{"access_token": "eyJhbGciOi...", "token_type": "bearer", "expires_in": 1800,
 "user": {"user_id": 2, "username": "cleo", "email": "cleo@example.com", "full_name": "Cleo Clerk",
          "role": "clerk", "is_active": true, "created_at": "...", "updated_at": "..."}}
```

## 3. Tickets: `/api/v2/tickets`

| Method and path | Role | Answer |
| --- | --- | --- |
| `GET /tickets` | user | 200 `TicketPage`. Requesters get only their own tickets |
| `POST /tickets` | user | 201 `TicketDetail` + `Location`. 403 if a requester sets an agent-only field |
| `GET /tickets/{id}` | user | 200 `TicketDetail`; 404 if missing or not visible |
| `PATCH /tickets/{id}` | user (own, not closed) / clerk | 200 `TicketDetail`; 400 empty body; 403 field not allowed |
| `POST /tickets/{id}/assign` | clerk | body `{"assignee_id": 3}` or `{"assignee_id": null}`; 200 `TicketDetail`; 400 not an active agent or admin |
| `DELETE /tickets/{id}` | admin | 204; comments are deleted with it, the activity history is kept. 403 on servers whose database login may not delete tickets (`app.db_roles`, used in staging): close the ticket instead |
| `GET /tickets/{id}/comments` | user (visible ticket) | 200 `[Comment]`, oldest first |
| `POST /tickets/{id}/comments` | reporter or clerk | body `{"body": "..."}` (1–5,000 characters); 201 `Comment`; viewers get 403 |
| `GET /tickets/{id}/activity` | user (visible ticket) | 200 `[Activity]`, newest first |

**List parameters** (all optional):

| Parameter | Meaning |
| --- | --- |
| `q` | Search ticket ID, title, description and customer name (case-insensitive; `%` and `_` are literal) |
| `status` | `new` (shown as Open), `in_progress`, `pending`, `resolved`, `closed`, or several separated by commas |
| `open_only` | `true`: only unresolved tickets (`new`, `in_progress` and `pending`) |
| `priority` | `low`, `medium`, `high`, `critical`, or several separated by commas: `high,critical` |
| `category_id` | a category's ID, or `none` (uncategorised) |
| `assignee` | `me`, `none` (unassigned) or a user ID |
| `mine` | `true`: only tickets I reported |
| `customer_id` | a customer's ID |
| `created_from`, `created_to` | created on these days or between them (server's local dates, inclusive) |
| `opened_from`, `opened_to` | `opened_on` on these days or between them |
| `sla` | `breached`, `at_risk` (under 20% of the target left) or `on_track`; unresolved tickets only |
| `waiting_on_me` | `true`: agents, assigned to me, new or in progress, and I did not write the last comment; others, my pending tickets |
| `resolved_from`, `resolved_to` | first moved to resolved or closed in the app on these days (and resolved or closed now) |
| `backlog_on` | unresolved at the end of that day (`YYYY-MM-DD`) |
| `first_response` | `under_1h`, `1_4h`, `4_24h`, `over_24h` or `none`: time to the first comment by anyone but the reporter |
| `resolved_in_app` | `true`: resolved or closed in the app at least once; `false`: never (imported already done) |
| `sort` | `updated_at` (default), `created_at`, `opened_on`, `priority`, `status`, `ticket_id`, `title` |
| `order` | `desc` (default) or `asc` |
| `limit`, `offset` | paging, default 20 and 0 |

**Create body** (`TicketCreate`):

| Field | Who | Rules |
| --- | --- | --- |
| `title` | anyone | required, 3–200 characters |
| `description` | anyone | up to 10,000 characters |
| `priority` | anyone | default `medium` |
| `category_id` | anyone | an active category |
| `customer` | support agents | 1–100 characters; default the reporter's full name |
| `estimate_hours` | support agents | 0–99,999; default 0 |
| `opened_on` | support agents | date, today or earlier (422 for a future date); default today |
| `status` | support agents | default `new` |
| `assignee_id` | support agents | an active support agent or admin |

The ID is generated: `T-1000`, `T-1001`, … (the source and v1 own `T-000` to `T-999`; numbers are never reused).

**Patch body** (`TicketPatch`): send only the fields to change. Requesters may change `title`,
`description`, `category_id` and `priority` of their own tickets until they are closed; support agents
may also change `status`, `assignee_id`, `customer`, `estimate_hours`, `opened_on` and `notes`.
`null` clears `category_id`, `assignee_id`, `description` or `notes`; any other `null` is a 422.
Each field that really changes is recorded in the activity log in the same transaction.

**TicketDetail:**

```json
{"ticket_id": "T-1000", "title": "VPN is down", "description": null, "customer": "Uma User",
 "estimate_hours": 0.0, "opened_on": "2026-12-18", "status": "new", "priority": "high", "notes": null,
 "category": {"category_id": 3, "name": "Network"},
 "reporter": {"user_id": 5, "username": "uma", "full_name": "Uma User"},
 "assignee": null, "comment_count": 0,
 "created_at": "2026-12-18T07:10:02+00:00", "updated_at": "2026-12-18T07:10:02+00:00"}
```

**Activity:**

```json
{"activity_id": 57, "ticket_id": "T-1000", "action": "status_changed", "field": "status",
 "old_value": "new", "new_value": "pending",
 "actor": {"user_id": 2, "username": "cleo", "full_name": "Cleo Clerk"}, "created_at": "..."}
```

Actions: `created`, `updated`, `status_changed`, `priority_changed`, `assigned`, `unassigned`,
`commented`, `deleted`, `seeded`.

```bash
TOKEN=...   # from /api/v2/auth/login
curl -s "http://127.0.0.1:8000/api/v2/tickets?q=vpn&open_only=true&sort=priority" -H "Authorization: Bearer $TOKEN"
curl -s -X PATCH http://127.0.0.1:8000/api/v2/tickets/T-102 -H "Authorization: Bearer $TOKEN" \
     -H "Content-Type: application/json" -d '{"status": "pending", "priority": "high"}'
```

## 4. Categories: `/api/v2/categories`

| Method and path | Role | Answer |
| --- | --- | --- |
| `GET /categories` | user | 200 `[Category]` (active ones; admins may add `include_inactive=true`) |
| `POST /categories` | admin | body `name` (2–50), `description?` (≤ 200); 201; 409 name taken (case-insensitive) |
| `PATCH /categories/{id}` | admin | `name?`, `description?`, `is_active?`; 200; 404; 409 |
| `DELETE /categories/{id}` | admin | 204; 409 if tickets use it (deactivate it instead) |

`Category`: `category_id`, `name`, `description`, `is_active`, `ticket_count`.

## 5. Users: `/api/v2/users`

| Method and path | Role | Answer |
| --- | --- | --- |
| `GET /users` | admin | 200 `UserPage`; filters `q` (username, name, email), `role`, `is_active`, `limit`, `offset` |
| `GET /users/assignable` | clerk | 200 `[{user_id, username, full_name, role}]`: active support agents and admins |
| `POST /users` | admin | body `username`, `full_name`, `password`, `email?`, `role` (default `user`); 201 + `Location`; 409 |
| `GET /users/{id}` | admin | 200 `User`; 404 |
| `PATCH /users/{id}` | admin | `full_name?`, `email?`, `role?`, `is_active?`, `password?`; 200. A role change, deactivation or new password ends the user's sessions. Admins cannot change their own role or deactivate themselves (409) |

Users are never deleted, only deactivated, so their tickets, comments and history keep an author.
Usernames listed in `config/users.json` are reserved for those bootstrap accounts.

## 6. Dashboards and activity

| Method and path | Role | Answer |
| --- | --- | --- |
| `GET /public/overview` | none | The landing page's figures: `tickets` (`total`, `unresolved`, `resolved`), active `categories` (`category_id`, `name`, `description`, `tickets`), `sla_target_hours`, `registration_open`, `api_docs`. No ticket or person is ever included. `tickets` and each category's `tickets` are null while `PUBLIC_STATS=false` (the default when `APP_ENV=prod`) |
| `GET /dashboard` | user | Counts, KPIs with trends, SLA, my work, charts and recent activity (below) |
| `GET /dashboard/analytics` | user | Created vs resolved, backlog trend, workload, first response, top customers, categories, ages, resolution times |
| `GET /sla-targets` | user | `{"critical": 4, "high": 8, "medium": 24, "low": 72}`: hours to resolve per priority |
| `PUT /sla-targets` | admin | body with only the priorities to change, each 0.1–8,760 hours (rounded to one decimal); 200 all targets; 400 empty body; 422 out of range |
| `GET /admin/overview` | admin | `users` (`by_role`, `active`, `inactive`), `workload` (open tickets per active agent), `by_category` |
| `GET /activity` | admin | `ActivityPage`, newest first; filters `ticket_id`, `actor_id`, `action`, `limit` (default 25), `offset` |

**Dashboard parameters** (both dashboard calls take the same ones):
- `range`: `today`, `7d`, `30d`, `90d`, `all` (the API's default; the web page defaults to `30d`) or `custom` with `from` and
  `to` (`YYYY-MM-DD`, at most 731 days, ending today at the latest). 422 otherwise.
- `status`, `priority`, `category_id`, `assignee`, `customer_id`: as in the ticket list.

**Every number comes with its list.** Each figure is `{"value": 12, "query": {...}}`: `GET /tickets` with that query
lists exactly those 12 tickets. `query` is `null` (and `value` 0) when the filters rule the figure out.

`/dashboard` returns `scope` (`all`, or `mine` for requesters), `filters`, `period` (`from`, `to`, `days`, `previous_from`,
`previous_to`, `unit`: `day` up to 14 days, else `week`), `generated_at`, `me`, `counts` and `by_status` / `by_priority`
(plain numbers, as before), `kpis` (each with `previous`, `previous_query` for the period just before, `better`: `up`,
`down` or `null`, and `spark`: the last 7 days), `status_chart`, `priority_chart`, `sla` (`targets`, `at_risk_share`,
`states`), `my_work` (`role`, `items`; not narrowed by the filters or range), `options` (categories, assignees,
customers for the filter lists), `recent_activity` (10, in the range, leaving out the system's `seeded` data clean-ups) and `tickets`.

`/dashboard/analytics` returns `period`, `flow` (per day or week: `created`, `resolved`), `backlog_trend` (unresolved at
the end of each day or week, as `flow`), `workload`, `first_response` (`buckets`, `responded`, `median_seconds`),
`top_customers` (5), `backlog_age`, `by_category`, `resolution` (as before, plus `done_query`, `imported_query`,
`timed_query`) and the earlier `weeks` (8 × `week_start`, `created`, `resolved`). Requesters: own tickets only.

Pipeline changes appear in `/activity` and a ticket's history with `actor: null` and the actions `imported`,
`updated` or `status_changed`.

## 7. Data pipeline: `/api/v2/pipeline`

Admins only (401 without a token, 403 below admin). How runs work is in [pipeline.md](pipeline.md).

| Method and path | Answer |
| --- | --- |
| `GET /pipeline/summary` | `runs` (count per status), `totals` (sums of `records_read`, `duplicates`, `rejected`, `accepted`, `inserted`, `updated`, `unchanged`, `failed`), `rejections_by_rule` (`kind`, `rule`, `n`), `recent_runs` (10), `stale_runs` (IDs of runs still `running` after `stale_after_minutes`, from `PIPELINE_STALE_MINUTES`; reported, never changed) |
| `GET /pipeline/sources` | the files that may be run: `path`, `kind` (`csv`, `json`, `api`), `size_bytes`, `modified_at`, `loaded_by_run` (the succeeded run that loaded this exact content, or null) |
| `GET /pipeline/runs` | `PipelineRunPage`, newest first; `status` filter, `limit` (1–100, default 20), `offset` |
| `POST /pipeline/runs` | body `{"source": "<a path from /sources>", "strict": false, "force": false}`; runs it now; **201** + `Location` with the run, whatever its status (`succeeded`, `blocked`, `failed`, `skipped`). 400 for a path not in `/sources` |
| `GET /pipeline/runs/{run_id}` | `PipelineRunOut`; 404 if unknown |
| `POST /pipeline/runs/{run_id}/resume` | continues a failed run from its checkpoint; 409 if the run is not failed or running |
| `GET /pipeline/runs/{run_id}/rejections` | `RejectionPage` ordered by row: `row_number`, `ticket_id`, `kind` (`duplicate`, `contract`, `business_rule`), `rule`, `reason`, `record` (the row as received); `kind` filter, `limit` (1–200, default 50), `offset` |

`PipelineRunOut` fields:

| Group | Fields |
| --- | --- |
| Identity and source | `run_id`, `source_kind`, `source_name`, `source_checksum`, `strict` |
| Progress | `status`, `completed_stages`, `failed_stage`, `error`, `load_attempts` |
| Counts | `records_read`, `duplicates`, `rejected`, `accepted`, `inserted`, `updated`, `unchanged`, `failed` |
| Detail | `metrics` (quality figures, gate failures, reconciliation), `log` (`at`, `stage`, `message`) |
| Who and when | `triggered_by_username`, `started_at`, `finished_at` |

## 8. API v1 (course contract)

Unchanged from Modules 14 and 15 and verified by `checks/check_api.py` and `checks/check_access.py`:

| Method and path | Role | Notes |
| --- | --- | --- |
| `POST /token` | none | form fields `username`, `password`; `{"access_token", "token_type": "bearer"}`. Shares the login limiter |
| `GET /api/v1/tickets` | viewer | `status` (new, in_progress, resolved), `limit` (1–100, default 10), `offset`; sorted by ID |
| `GET /api/v1/tickets/{key}` | viewer | 200 or 404 `{"error": {"code": "not_found", "message": "T-999 not found"}}` |
| `POST /api/v1/tickets` | clerk | `ticket_id` (`^T-\d{3}$`), `customer`, `estimate_hours`, `opened_on`, `status`; 201 + `Location`; 409 |
| `PATCH /api/v1/tickets/{key}` | clerk | `status?`, `estimate_hours?`; 400 if empty |
| `GET /api/v1/tickets/summary` | viewer | Module 23, built from `docs/specs/summary.md`: `total`, `by_status` (new, in_progress, resolved; zeros shown; `pending` counts as in_progress and `closed` as resolved), `total_estimate_hours`, `attention` (the new tickets' IDs) |

Compatibility notes for v1 clients:

- Requesters (role `user`) get 403 on v1. It exposes every ticket, so it starts at `viewer`.
- Tickets managed through v2 may carry the statuses `pending` and `closed`.
- v1 writes are not recorded in the activity log. That is the course's behaviour, kept so v1 stays as published.

Operations (Module 28), on every route:

- Every response carries `X-Request-ID`: the caller's (up to 64 characters) or a new one. The server logs one JSON
  line per request with `request_id`, `trace_id`, `method`, `route`, `status` and `duration_ms`.
- `GET /metrics` (no sign-in, not in Swagger) serves `http_requests_total` and `http_request_duration_seconds` by
  method and route template, in Prometheus format. In production, expose it only to the monitoring network.

## 9. Model scoring and the assistant (Modules 19 and 21)

| Method and path | Role | Notes |
| --- | --- | --- |
| `POST /api/v1/tickets/score` | viewer | Body: `estimate_hours` (≥ 0), `attachments` (≥ 1), `is_urgent` (0 or 1), `customer_past_breaches` (≥ 0), `queue_size` (≥ 0), `channel` (`email` or `phone`). 200 `{"score", "flag", "model", "threshold"}`; 422 on bad input; 503 until `models/final.joblib` exists |
| `POST /api/v1/assistant/ask` | viewer | Body: `question` (up to 500 characters are answered). 200 `{"answer", "sources", "tools", "redacted", "trace_id", "model", "prompt_version", "cached", "cost", "latency_ms"}`; 400 "Question refused: …" (empty, too long or a likely prompt injection); 429 once the day's `LLM_DAILY_BUDGET` is spent |
| `GET /api/v1/assistant/usage` | admin | Today's spend and budget, calls, cache hits, p95 latency and the models in use |

- Both use the same bearer token as v2, so the web UI's **Assistant** page calls them directly.
- The assistant only reads (ticket counts, one ticket, the handbook). Requesters get 403 because v1 tools see every ticket.
- Browser apps on the origins in `CORS_ORIGINS` (default `http://localhost:5173` and `http://localhost:4200`) may
  call the API with GET, POST, PUT, PATCH and DELETE and the `Authorization` and `Content-Type` headers (Module 16).
