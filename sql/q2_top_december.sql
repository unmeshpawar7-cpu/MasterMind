-- Module 6 | SQLite and SQL queries
-- Q2 · BETWEEN, ORDER BY DESC, LIMIT
-- Question: The 5 rows with the largest estimate_hours whose opened_on is in December 2026: ticket_id, opened_on, estimate_hours, largest first (then ticket_id).
SELECT ticket_id, opened_on, estimate_hours
FROM tickets
WHERE opened_on BETWEEN '2026-12-01' AND '2026-12-31'
ORDER BY estimate_hours DESC, ticket_id
LIMIT 5;
