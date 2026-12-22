# Change requests for the capstone (from the collections lead)

Your CR is your seat number modulo 4, plus 31: seat 1 → CR-32, seat 2 → CR-33, seat 3 → CR-34, seat 4 → CR-31, and so on.
The code is src/app/notices: you have not seen it before. Write the spec yourself (Step 2); ask the product owner
(the facilitator) about anything the request leaves open, and write the answer in your spec.

## CR-31 · Do not contact

Some `customer` names must not receive notices. Ops keep them in config/no_contact.txt, one name per line. The names in
the file may differ from the data in capitals and surrounding spaces. If the file is missing, everyone gets notices, as now.

## CR-32 · When the first notice goes out

Ops want to set when the first notice goes out with the environment variable NOTICE_FIRST_DAYS (whole days; 14 when it
is not set). A bad value must stop the run, the command line or batch.run, with an error that names the variable.

## CR-33 · Escalation

From 120 days, a notice becomes level 4, titled "Escalation". The summary line must count escalations too, as:
`Reminders: a, second: b, final: c, escalation: d (total n)`.

## CR-34 · Letters say how late

Every letter must show a reference line `Ref: <ID>-L<level>`, which ops quote on calls, and a line
`Days since opened_on: <n>`, both straight after the Date line. Nothing else in the letter changes.
