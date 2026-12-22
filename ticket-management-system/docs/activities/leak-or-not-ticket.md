# Activity 1: Leak or not? (Ticket triage)

The question: Will this ticket miss its response deadline (SLA)?
We must answer when the ticket is opened.

For each column, write K (known at that moment: may be a feature), L (leak: recorded after the outcome)
or X (never a feature: ID, date, the label). One reason each. You have 3 minutes.

| Column | K, L or X | Why |
| --- | --- | --- |
| history_id | X | an ID: memorising it is not a pattern |
| customer | K | known when the ticket arrives, but too many values for 600 rows; `customer_past_breaches` carries its signal |
| opened_on | X | the date is used to split train and test, not as a cause |
| estimate_hours | K | estimated at intake |
| attachments | K | attached when the ticket is raised |
| is_urgent | K | set at intake |
| customer_past_breaches | K | counted from earlier tickets only |
| queue_size | K | the queue length at the moment of opening |
| channel | K | email or phone, known at intake |
| resolution_hours | L | only known after the ticket is resolved, after the outcome |
| breached_sla | X | the label itself |
