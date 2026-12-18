# Module 13 lab kit: Gate 2 · Integrated data delivery checkpoint

| Path | Who gets it | What it is |
| --- | --- | --- |
| module13-participant-pack.zip | Participants, at the start of Module 13 | The same files as participant/, ready to share |
| participant/gate2-sql/<app>/ | Participants | QUESTIONS.md, gate2.sql (a new, unseen batch), answers/q1-q6.sql (blank), run_sql.py, grade_sql.py |
| participant/review_v02.py | Squads | The v0.2 pipeline review: runs the Module 10-12 checkers and the tests, reruns the pipeline on a scratch database, checks Git hygiene; scores out of 10 |
| facilitator/gate2-sql/<app>/answers/ | Facilitator only | Model answers for the six questions |
| facilitator/score_sheet.csv | Facilitator only | One row per participant: SQL score, squad review score, Gate 2 result |

Never share facilitator/. The grader stores fingerprints of the expected results, not the answers.

Gate 2 is passed when the participant's SQL lab is 7 of 10 or more AND their squad's review is 7 of 10 or more.
Retake for the SQL lab: another app's pack (same skills, different tables). Everything is standard-library
Python and SQLite; the model answers also give the same results on PostgreSQL 16.
