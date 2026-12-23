-- Module 6 | SQLite and SQL queries
-- Q4 · GROUP BY with HAVING
-- Question: Each customer with 4 or more rows: the customer, how many rows (as n) and the total estimate_hours (as total); most rows first, then customer.
SELECT customer, COUNT(*) AS n, ROUND(SUM(estimate_hours), 2) AS total
FROM tickets
GROUP BY customer
HAVING COUNT(*) >= 4
ORDER BY n DESC, customer;
