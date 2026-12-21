# Problem card: Ticket triage

Fill every line before anyone trains a model. Replace each TODO with one or two sentences.

| Line | Answer |
| --- | --- |
| Question (yes or no, about the future) | Will this ticket miss its response deadline (SLA)? |
| Label (column, and what 1 means) | breached_sla: 1 means yes, it happened. |
| Moment of prediction (when we must answer) | When the ticket is opened. |
| Features (only what we know at that moment) | estimate_hours, attachments, is_urgent, customer_past_breaches, queue_size, channel. |
| Leaks we found (and when they are recorded) | resolution_hours: resolution time is only known after the ticket is closed. The ID and the date are not features either. |
| Action (what a person does with a 1) | The lead assigns it to a senior agent straight away. |
| Cost of a miss (fn) vs a false alarm (fp) | A miss costs more than a false alarm, which only costs a few minutes of checking. |
| Metric we will report, and why | Recall (how many real 1s we catch), with precision beside it; not accuracy, because about 14% of rows are 1. |
| Baseline to beat (numbers from the report) | Always 0: accuracy 0.855, recall 0.0. The rule (is_urgent = 1): precision 0.406, recall 0.542. |
| Who might be served worse (groups) | The rule's recall is email 0.818, phone 0.308: the phone group gets worse help. |
| Decision: ML now, a rule now, or not ML | Use the rule now and keep collecting labels; try ML in Module 18 only if it beats the rule's recall for every channel. |
