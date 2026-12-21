-- Module 8 | Day 4 | Worklog reconciliation
-- r3_orphan_sources · NOT EXISTS (the other anti join)
-- Question: Every work log whose ticket_ref matches no ticket_id exactly: worklog_id, ticket_ref, hours_logged; sorted by worklog_id.
SELECT s.worklog_id, s.ticket_ref, s.hours_logged
FROM worklogs AS s
WHERE NOT EXISTS (
    SELECT 1 FROM tickets AS r WHERE r.ticket_id = s.ticket_ref
)
ORDER BY s.worklog_id;
