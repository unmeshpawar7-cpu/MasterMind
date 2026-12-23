# Course checkers

Self-checkers from the *Zero to Production* course, one per lab. They grade the project from the outside: change
the code, never a checker, to make one pass.

Run them from `ticket-management-system/`, not from this folder (their own usage lines predate it):

```bash
uv run python checks/check_api.py
```

On Windows, set `PYTHONUTF8=1` first (`$env:PYTHONUTF8 = "1"` in PowerShell), because some checkers print `₹`.

| Modules | Checkers | Needs |
| --- | --- | --- |
| 3-5 | `check_models`, `check_loaders`, `check_tests`, `check_gate1` | `check_gate1` grades your own branch, so CI skips it |
| 6-8 | `check_sql`, `check_schema`, `check_migrations`, `check_recon` | |
| 9-12 | `check_clean`, `check_transform`, `check_contract`, `check_ingest`, `check_pipeline` | `check_pipeline`: the landing file (below) |
| 13 | `review_v02` | the landing file; run the other checks first |
| 14-16 | `check_api`, `check_access`, `check_ui` | |
| 17-19 | `check_reasoning`, `check_model`, `check_eval` | `check_eval`: a scratch database (below) |
| 20-21 | `check_llm`, `check_assistant`, `checkpoint` | `check_assistant`, `checkpoint`: a scratch database (below) |
| 22-25 | `check_spec`, `check_summary`, `check_change`, `check_capstone` | |
| 26-29 | `check_container`, `check_cloud`, `check_obs`, `check_release` | Docker; without it the live parts are marked TODO |
| 30 | `check_incident --who YOURNAME` | your own timed incident, so CI skips it |

**Landing file.** Copy the course's file in first: `mkdir -p data/landing && cp data/kit/tickets_api.csv data/landing/`.

**Scratch database.** These sign in as the training account `vera`, which works only while the database holds nothing
but training accounts:

```bash
export DATABASE_URL=sqlite:///db/check_eval.db
uv run alembic upgrade head
uv run python checks/check_eval.py
```

When the checkers moved into this folder, only the lines that locate the project were changed, in `check_loaders.py`,
`check_models.py` and `review_v02.py`. The grading is the same.
