# Gate 2 · timed SQL lab · Ticket triage

15 minutes, on your own. Allowed: your notes, your repository, the SQL cheat sheet and the SQLite or PostgreSQL docs. Not allowed: AI assistants, or help from anyone else.

Tables: customers (customer_id, name) · tickets (ticket_id, customer_id, estimate_hours, opened_on, status) · worklogs (worklog_id, ticket_ref, customer_name, hours_logged, logged_on). This is a new batch: the IDs are not your app's.

Write one SELECT per file in answers/. Try a query:  uv run python run_sql.py answers/q1.sql
Score yourself any time:  uv run python grade_sql.py

| # | Question | Skill | Points |
| --- | --- | --- | --- |
| 1 | Every ticket whose opened_on is in January 2027: ticket_id, opened_on, status; sorted by opened_on, then ticket_id. | Filter and sort (Module 6) | 1 |
| 2 | For each customer name: the name, the number of tickets, and their total estimate_hours (rounded to 2 decimals); sorted by the total, highest first, then by name. | Join and group (Modules 6, 8) | 2 |
| 3 | The tickets whose estimate_hours is above the average estimate_hours of all tickets: ticket_id, estimate_hours; sorted by estimate_hours, highest first, then ticket_id. | Subquery (Module 6) | 1.5 |
| 4 | The worklogs whose ticket_ref matches no ticket_id exactly (orphans): worklog_id, ticket_ref; sorted by worklog_id. | Anti-join (Module 8) | 1.5 |
| 5 | The tickets with no worklog at all (exact match on ticket_ref): ticket_id, status; sorted by ticket_id. | LEFT JOIN ... IS NULL (Module 8) | 2 |
| 6 | The tickets that have worklogs, where the total hours_logged differs from estimate_hours: ticket_id, estimate_hours, the total hours_logged (rounded to 2 decimals); sorted by ticket_id. | Reconciliation (Module 8) | 2 |

Pass mark: 7 of 10. Columns must come in the order asked; column names don't matter; numbers are compared rounded to 2 decimals.
