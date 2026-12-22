# API spec: Ticket triage API, version 1

Status: agreed after review · Owner: the squad · The contract for the code, for check_api.py, for tests/acceptance and for the agent tasks

## Purpose

Let other programs (the UI in Module 16, the ML service in Stage 5) read and change tickets over HTTP, with the same rules as the data contract (Module 10).

## Resource

One ticket: `ticket_id` (pattern `^T-\d{3}$`), `customer` (1–100 characters), `estimate_hours` (0 or more), `opened_on` (a date, YYYY-MM-DD), `status` (one of `new`, `in_progress`, `resolved`).

## Endpoints

| Method and path | Does | Success | Errors |
| --- | --- | --- | --- |
| GET /health | Is the API up? | 200 {"status": "ok"} | - |
| GET /api/v1/tickets | A page of tickets, sorted by ID | 200 page | 422 bad limit, offset or status |
| GET /api/v1/tickets/{id} | One ticket | 200 | 404 |
| POST /api/v1/tickets | Create one | 201 + Location header | 409 ID exists · 422 breaks a rule |
| PATCH /api/v1/tickets/{id} | Change status and/or estimate_hours | 200 | 400 nothing to change · 404 · 422 |

## Acceptance criteria

1. Given T-101 exists, when I GET /api/v1/tickets/T-101, then I get 200 and its five fields.
2. Given T-999 does not exist, when I GET it, then I get 404 with error code `not_found`.
3. When I POST a valid new ticket without a status, then I get 201, a Location header pointing at it, and status `new`.
4. When I POST an ID that already exists, then I get 409 with error code `conflict`.
5. When I POST a body that breaks a rule (bad ID, empty customer, negative estimate_hours, unknown status, an extra field), then I get 422 with error code `validation_error` and a detail naming each field.
6. When I PATCH {"status": ...} with an allowed status, then I get 200 and a later GET shows the change.
7. When I PATCH an empty body, then I get 400 with error code `bad_request`.
8. When I GET /api/v1/tickets?limit=5, then I get 5 items, `total` 30, and `next_offset` 5; on the last page `next_offset` is null.
9. When I GET /api/v1/tickets?status=new, then every item has that status.
10. When I ask for limit 0 or limit 101, then I get 422.

## Error shape (every error)

    {"error": {"code": "not_found", "message": "T-999 not found"}}

Codes: `bad_request` (400), `not_found` (404), `conflict` (409), `validation_error` (422, with `details`: one {"field", "problem"} per problem).

## Versioning

Version 1 never removes or renames a field, and never changes a field's meaning. Adding an optional field is allowed. Anything else is version 2, at /api/v2, while version 1 keeps working.

## Out of scope (version 1)

- Deleting a ticket: version 1 has no DELETE; a status change is enough. Version 2 (`/api/v2`) deletes, for admins.
- Logins and roles are not part of this resource contract: Module 15 added them (spec v1.1), and API_DOCUMENTATION.md lists who may call what.
- Sorting by anything but the ID, and searching by `customer`: version 2's ticket list does both.

## Open questions

- Should a version 1 client ever delete a ticket? Answered for version 2 only: admins may. Version 1 stays without DELETE.
- Is 10 the right default page size? Kept at 10; the UI (Module 16) asks for the page size it wants.
