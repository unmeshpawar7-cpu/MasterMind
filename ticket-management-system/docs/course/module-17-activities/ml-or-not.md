# Activity 2: ML, a rule, or not at all?

For each idea, choose ML, RULE or NOT (do nothing with software, or ask a person), and give one reason.
You have 2 minutes; then compare with the next table.

| # | Idea | ML, RULE or NOT | Why |
| --- | --- | --- | --- |
| 1 | Flag invoices whose amount differs from the purchase order by more than 2% | RULE | a fixed 2% threshold is a rule; no learning needed |
| 2 | Guess which tickets will miss the SLA, from 3 years of labelled tickets with 40 columns each | ML | lots of labelled history and many columns: what a model is for (our Modules 17-19 work) |
| 3 | Predict which of our 12 enterprise contracts will not renew | NOT | 12 contracts are too few to learn from: ask the account managers |
| 4 | Reject loan-style credit decisions automatically, with no way to explain them | NOT | a decision people can't explain or appeal should not be automated |
| 5 | Score every stock item for stock-out risk, but nobody will act on the score | NOT | a score nobody acts on changes nothing |
| 6 | Sort incoming emails into 30 categories, from 200,000 past emails already sorted by people | ML | 200,000 examples already labelled by people: a classic text classifier |
