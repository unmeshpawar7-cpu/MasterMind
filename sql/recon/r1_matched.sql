-- Module 8 | Day 4 | Worklog reconciliation
-- r1_matched · INNER JOIN
-- Question: Every work log whose ticket_ref matches a ticket_id exactly: ticket_id, worklog_id, estimate_hours, hours_logged; sorted by ticket_id, worklog_id.
SELECT r.ticket_id, s.worklog_id, r.estimate_hours, s.hours_logged
FROM tickets AS r
JOIN worklogs AS s ON s.ticket_ref = r.ticket_id
ORDER BY r.ticket_id, s.worklog_id;
