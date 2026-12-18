-- Q4 (1.5 points) · Anti-join (Module 8)
-- The worklogs whose ticket_ref matches no ticket_id exactly (orphans): worklog_id, ticket_ref; sorted by worklog_id.

SELECT s.worklog_id, s.ticket_ref
FROM worklogs AS s
LEFT JOIN tickets AS t ON t.ticket_id = s.ticket_ref
WHERE t.ticket_id IS NULL
ORDER BY s.worklog_id;
