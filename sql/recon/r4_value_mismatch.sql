-- Module 8 | Day 4 | Worklog reconciliation
-- r4_value_mismatch · A join with a tolerance
-- Question: Exact matches whose hours_logged differs from estimate_hours by more than 1.0: ticket_id, worklog_id, estimate_hours, hours_logged, difference (hours_logged - estimate_hours, rounded to 2 decimals); sorted by ticket_id, worklog_id.
SELECT r.ticket_id, s.worklog_id, r.estimate_hours, s.hours_logged,
       ROUND(s.hours_logged - r.estimate_hours, 2) AS difference
FROM tickets AS r
JOIN worklogs AS s ON s.ticket_ref = r.ticket_id
WHERE ABS(s.hours_logged - r.estimate_hours) > 1.0
ORDER BY r.ticket_id, s.worklog_id;
