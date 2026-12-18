-- Q2 (2 points) · Join and group (Modules 6, 8)
-- For each customer name: the name, the number of tickets, and their total estimate_hours (rounded to 2 decimals); sorted by the total, highest first, then by name.

SELECT p.name, COUNT(*) AS n, ROUND(SUM(t.estimate_hours), 2) AS total
FROM tickets AS t
JOIN customers AS p ON p.customer_id = t.customer_id
GROUP BY p.name
ORDER BY total DESC, p.name;
