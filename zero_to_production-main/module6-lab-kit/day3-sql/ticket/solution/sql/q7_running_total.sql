-- Stretch · a running total with SUM() OVER (ORDER BY ...)
-- Question: every row in opened_on order with the running total of estimate_hours so far.
SELECT ticket_id, opened_on, estimate_hours,
       ROUND(SUM(estimate_hours) OVER (ORDER BY opened_on, ticket_id), 2) AS running_total
FROM tickets
ORDER BY opened_on, ticket_id;
