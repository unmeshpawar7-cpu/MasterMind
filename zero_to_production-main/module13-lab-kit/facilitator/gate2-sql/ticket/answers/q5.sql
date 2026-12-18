-- Q5 (2 points) · LEFT JOIN ... IS NULL (Module 8)
-- The tickets with no worklog at all (exact match on ticket_ref): ticket_id, status; sorted by ticket_id.

SELECT t.ticket_id, t.status
FROM tickets AS t
LEFT JOIN worklogs AS s ON s.ticket_ref = t.ticket_id
WHERE s.worklog_id IS NULL
ORDER BY t.ticket_id;
