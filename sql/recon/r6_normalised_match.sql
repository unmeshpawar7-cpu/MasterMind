-- Module 8 | Day 4 | Worklog reconciliation
-- r6_normalised_match · Matching messy keys
-- Question: Work logs that match no ticket_id exactly, but do match once both sides are upper-cased with spaces and dashes removed: worklog_id, ticket_ref, ticket_id; sorted by worklog_id.
SELECT s.worklog_id, s.ticket_ref, r.ticket_id
FROM worklogs AS s
JOIN tickets AS r
  ON REPLACE(REPLACE(UPPER(TRIM(s.ticket_ref)), ' ', ''), '-', '') = REPLACE(REPLACE(UPPER(TRIM(r.ticket_id)), ' ', ''), '-', '')
WHERE s.ticket_ref <> r.ticket_id
ORDER BY s.worklog_id;
