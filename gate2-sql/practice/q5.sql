-- Module 13 | AI-generated practice example, separate from the timed exercise
SELECT t.ticket_id, t.status
FROM tickets t LEFT JOIN worklogs w ON w.ticket_ref = t.ticket_id
WHERE w.worklog_id IS NULL
ORDER BY t.ticket_id;
