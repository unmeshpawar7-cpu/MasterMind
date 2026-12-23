-- Module 13 | AI-generated practice example, separate from the timed exercise
SELECT w.worklog_id, w.ticket_ref
FROM worklogs w
WHERE NOT EXISTS (SELECT 1 FROM tickets t WHERE t.ticket_id = w.ticket_ref)
ORDER BY w.worklog_id;
