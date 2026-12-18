-- Q6 (2 points) · Reconciliation (Module 8)
-- The tickets that have worklogs, where the total hours_logged differs from estimate_hours: ticket_id, estimate_hours, the total hours_logged (rounded to 2 decimals); sorted by ticket_id.

SELECT t.ticket_id, t.estimate_hours, ROUND(SUM(s.hours_logged), 2) AS total_hours_logged
FROM tickets AS t
JOIN worklogs AS s ON s.ticket_ref = t.ticket_id
GROUP BY t.ticket_id, t.estimate_hours
HAVING ROUND(SUM(s.hours_logged), 2) <> t.estimate_hours
ORDER BY t.ticket_id;
