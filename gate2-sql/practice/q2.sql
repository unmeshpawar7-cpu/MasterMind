-- Module 13 | AI-generated practice example, separate from the timed exercise
SELECT c.name, COUNT(*) AS n, ROUND(SUM(t.estimate_hours), 2) AS total
FROM customers c JOIN tickets t ON t.customer_id = c.customer_id
GROUP BY c.customer_id, c.name
ORDER BY total DESC, c.name;
