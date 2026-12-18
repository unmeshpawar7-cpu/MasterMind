# Gate 2 · participant pack

## Part 1 · Timed SQL lab (on your own, 15 minutes)

    unzip into a folder of your own, for example ~/gate2
    cd ~/gate2/gate2-sql/<app>               (invoice, ticket, stock or contract: your squad's app)
    open QUESTIONS.md and answers/q1.sql ... q6.sql
    uv run python run_sql.py answers/q1.sql    try a query (python3 works too; py on Windows)
    uv run python grade_sql.py                 your score, any time
    uv run python grade_sql.py --name "Your Name"     at "pens down": writes gate2_result.json

Allowed: your notes, your repository, the SQL cheat sheet, the SQLite or PostgreSQL docs.
Not allowed: AI assistants, or help from anyone else.

## Part 2 · v0.2 pipeline review (squad, 5 minutes)

    cd ~/<squad-repo> && git switch main && git pull
    cp ~/gate2/review_v02.py .
    uv run python review_v02.py
