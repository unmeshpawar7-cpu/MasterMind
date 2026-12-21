-- Module 6 | SQLite and SQL queries
-- Q6 · A window function: RANK() OVER (PARTITION BY ...)
-- Question: Rank the rows by estimate_hours within each status (1 = largest): status, ticket_id, estimate_hours, rank_in_status; sorted by status, rank_in_status, ticket_id.
SELECT status, ticket_id, estimate_hours,
       RANK() OVER (
           PARTITION BY status ORDER BY estimate_hours DESC
       ) AS rank_in_status
FROM tickets
ORDER BY status, rank_in_status, ticket_id;
