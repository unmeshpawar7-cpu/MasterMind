-- Module 6 | SQLite and SQL queries
-- Q1 · SELECT, WHERE, ORDER BY
-- Question: The ticket_id, customer and estimate_hours of every row in status 'new', earliest opened_on first (then ticket_id).
SELECT ticket_id, customer, estimate_hours
FROM tickets
WHERE status = 'new'
ORDER BY opened_on, ticket_id;
