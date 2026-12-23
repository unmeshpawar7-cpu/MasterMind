-- Module 13 | AI-generated practice example, separate from the timed exercise
SELECT ticket_id, opened_on, status
FROM tickets
WHERE opened_on >= '2027-01-01' AND opened_on < '2027-02-01'
ORDER BY opened_on, ticket_id;
