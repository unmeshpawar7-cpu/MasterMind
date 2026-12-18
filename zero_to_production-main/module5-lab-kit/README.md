# Module 5 lab kit: Testing, debugging and foundation checkpoint

Needs Python 3.10 or newer, uv, and pytest as a dev dependency (added in Module 4).
Run every command from a terminal (Git Bash on Windows), in your squad repository root.

| Path | Used in | What it is |
| --- | --- | --- |
| day2-safety-net/<app>/starter/ | Day 2 squad lab | tests/ (conftest.py, test_models.py, test_loaders.py) with TODOs, check_tests.py |
| day2-safety-net/<app>/solution/ | Facilitator | The finished tests |
| day3-gate1/<app>/starter/ | Day 3 Gate 1 (individual) | src/app/digest.py with 3 hidden bugs, src/app/loaders.py with logging TODOs, src/app/cli.py, tests/test_digest.py, tests/test_logging.py, check_gate1.py |
| day3-gate1/<app>/solution/ | Facilitator | The fixed digest.py and loaders.py |
| day3-gate1/gate1-mcq.md | Day 3 Gate 1 | The 20-question test (print one per person) |
| demo/day2/ | Live demos 1 and 2 | test_first.py, test_second.py |
| demo/day3/ | Live demos 3 and 4 | buggy_report.py, logging_demo.py |

<app> is invoice, ticket, stock or contract: the app your cohort voted for.

## Day 2: the test safety net (Driver)

    git switch main
    git fetch origin && git merge origin/main
    git switch -c feature/tests
    KIT=path/to/module5-lab-kit/day2-safety-net/<app>/starter
    cp -r $KIT/tests .
    cp $KIT/check_tests.py .
    uv run pytest
    uv run python check_tests.py

## Day 3: Gate 1 (everyone, on their own laptop)

    git switch main
    git fetch origin && git merge origin/main
    git switch -c gate1-<your-name>
    KIT=path/to/module5-lab-kit/day3-gate1/<app>/starter
    cp $KIT/src/app/digest.py $KIT/src/app/loaders.py $KIT/src/app/cli.py src/app/
    cp $KIT/tests/test_digest.py $KIT/tests/test_logging.py tests/
    cp $KIT/check_gate1.py .
    uv run python check_gate1.py

Each checker prints [PASS] or [TODO] for seven steps and a final "N of 7 checks passed".
