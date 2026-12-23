-- Module 13 | AI-generated practice example, separate from the timed exercise
SELECT t.ticket_id, t.estimate_hours, ROUND(SUM(w.hours_logged), 2) AS logged
FROM tickets t JOIN worklogs w ON w.ticket_ref = t.ticket_id
GROUP BY t.ticket_id, t.estimate_hours
HAVING ROUND(SUM(w.hours_logged), 2) <> ROUND(t.estimate_hours, 2)
ORDER BY t.ticket_id;
