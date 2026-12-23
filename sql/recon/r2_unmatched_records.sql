-- Module 8 | Day 4 | Worklog reconciliation
-- r2_unmatched_records · LEFT JOIN ... IS NULL (an anti join)
-- Question: Every ticket with no work log matching its ticket_id exactly: ticket_id, estimate_hours; sorted by ticket_id.
SELECT r.ticket_id, r.estimate_hours
FROM tickets AS r
LEFT JOIN worklogs AS s ON s.ticket_ref = r.ticket_id
WHERE s.worklog_id IS NULL
ORDER BY r.ticket_id;
