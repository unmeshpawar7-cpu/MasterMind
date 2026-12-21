-- Module 9 | Day 5 | Transformation
-- party_totals · the same question in SQL
-- Question: one row per customer: customer, n (count), total (sum of estimate_hours, 2 decimals); largest total first, then customer.
-- The table is called records (the checker loads the clean file into it).
SELECT customer, COUNT(*) AS n, ROUND(SUM(estimate_hours), 2) AS total
FROM records
GROUP BY customer
ORDER BY total DESC, customer;
