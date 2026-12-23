-- Module 6 | SQLite and SQL queries
-- Q5 · A CTE (WITH ... AS)
-- Question: Use a CTE named totals (one row per customer with its total estimate_hours). Return each customer whose total is above the average of those totals: customer, total; largest first.
WITH totals AS (
    SELECT customer, SUM(estimate_hours) AS total
    FROM tickets
    GROUP BY customer
)
SELECT customer, ROUND(total, 2) AS total
FROM totals
WHERE total > (SELECT AVG(total) FROM totals)
ORDER BY totals.total DESC, customer;
