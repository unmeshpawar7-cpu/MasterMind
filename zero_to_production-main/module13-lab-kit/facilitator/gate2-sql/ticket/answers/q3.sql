-- Q3 (1.5 points) · Subquery (Module 6)
-- The tickets whose estimate_hours is above the average estimate_hours of all tickets: ticket_id, estimate_hours; sorted by estimate_hours, highest first, then ticket_id.

SELECT ticket_id, estimate_hours
FROM tickets
WHERE estimate_hours > (SELECT AVG(estimate_hours) FROM tickets)
ORDER BY estimate_hours DESC, ticket_id;
