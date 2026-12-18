# Module 4 lab kit: Functions, modules and file handling

Needs Python 3.10 or newer and uv (https://docs.astral.sh/uv/). Run every command from a
terminal (Git Bash on Windows), in your squad repository.

| Path | Used in | What it is |
| --- | --- | --- |
| day2-file-loader/<app>/starter/ | Lab | pyproject.toml, data files, src/app/loaders.py with TODOs, src/app/cli.py, check_loaders.py |
| day2-file-loader/<app>/solution/ | Facilitator | The finished loaders.py (plus the same other files) |
| demo/ | Live demos | The functions, closure and decorator demo file |

<app> is invoice, ticket, stock or contract: the app your cohort voted for.

## Quick start (Driver, in the squad repository)

    git switch main
    git fetch origin && git merge origin/main
    git switch -c feature/file-loader
    KIT=path/to/module4-lab-kit/day2-file-loader/<app>/starter
    cp $KIT/pyproject.toml .
    cp -r $KIT/data .
    cp $KIT/src/app/loaders.py $KIT/src/app/cli.py src/app/
    cp $KIT/check_loaders.py .
    uv sync
    uv add --dev pytest
    uv run python check_loaders.py
