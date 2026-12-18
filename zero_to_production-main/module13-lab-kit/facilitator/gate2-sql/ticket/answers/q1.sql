-- Q1 (1 points) · Filter and sort (Module 6)
-- Every ticket whose opened_on is in January 2027: ticket_id, opened_on, status; sorted by opened_on, then ticket_id.

SELECT ticket_id, opened_on, status
FROM tickets
WHERE opened_on >= '2027-01-01' AND opened_on < '2027-02-01'
ORDER BY opened_on, ticket_id;
