-- Module 8 | Day 4 | Worklog reconciliation
-- r5_duplicates · A self join
-- Question: Pairs of work logs with the same ticket_ref: ticket_ref, first_id, second_id (first_id < second_id); sorted by ticket_ref.
SELECT a.ticket_ref, a.worklog_id AS first_id, b.worklog_id AS second_id
FROM worklogs AS a
JOIN worklogs AS b
  ON a.ticket_ref = b.ticket_ref AND a.worklog_id < b.worklog_id
ORDER BY a.ticket_ref;
