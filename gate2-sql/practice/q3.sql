-- Module 13 | AI-generated practice example, separate from the timed exercise
SELECT ticket_id, estimate_hours
FROM tickets
WHERE estimate_hours > (SELECT AVG(estimate_hours) FROM tickets)
ORDER BY estimate_hours DESC, ticket_id;
