-- Module 6 | SQLite and SQL queries
-- Q3 · GROUP BY with COUNT and SUM
-- Question: For each status: the status, how many rows (as n) and the total estimate_hours (as total, 2 decimals), sorted by status.
SELECT status, COUNT(*) AS n, ROUND(SUM(estimate_hours), 2) AS total
FROM tickets
GROUP BY status
ORDER BY status;
