# Gate 1 multiple-choice test

Zero to Production · Stage 1 · Foundations

20 questions · 15 minutes · one answer each · no notes, no AI assistant.

Name: ______________________________   Squad: ____________

1. Which command shows the folder you are in?
   A) pwd
   B) ls
   C) cd ~
   D) echo $HOME

2. Where should DATABASE_URL with a real password live in the squad repository?
   A) .env.example, committed
   B) README.md
   C) .env, which Git ignores
   D) src/app/config.py

3. You changed two files. Which command stages both for the next commit?
   A) git commit -a -m
   B) git status
   C) git push
   D) git add file1 file2

4. What does git switch -c feature/x do?
   A) Deletes the branch feature/x
   B) Creates branch feature/x and moves to it
   C) Merges feature/x into main
   D) Pushes feature/x to GitHub

5. Our squad rule for bringing main into your branch is:
   A) Delete the branch and start again
   B) Rebase, never merge
   C) Copy the files by hand
   D) Merge, never rebase

6. A pull request is mainly for:
   A) Asking a squad-mate to review a change before it joins main
   B) Backing up your laptop
   C) Running the app
   D) Installing packages

7. An AI assistant wrote 15 lines of your function. What must you do?
   A) Nothing; it is correct
   B) Delete the tests
   C) Read, run and understand every line, and note the AI help in the pull request
   D) Paste customer data in to check it

8. What is the type of the value read from a CSV cell "1200.50"?
   A) float
   B) str
   C) int
   D) Decimal

9. What does [r.status for r in records if r.status != "open"] build?
   A) A list of statuses that are not open
   B) A dict
   C) A set of all statuses
   D) A count

10. parse_record raises ValueError for a bad row. What does load_all do with it?
   A) Stops the program
   B) Retries the row
   C) Ignores the row silently
   D) Catches it and records an error message

11. What does @dataclass give the Invoice class for free?
   A) A database table
   B) Type checking at run time
   C) __init__ and a readable repr from the fields
   D) JSON export

12. What does a function with no return statement give back?
   A) 0
   B) None
   C) An empty string
   D) An error

13. Which two uv files do you commit?
   A) .venv and uv.lock
   B) requirements.txt and .venv
   C) Only .venv
   D) pyproject.toml and uv.lock

14. Path("data") / "invoices.csv" is better than "data/" + "invoices.csv" because:
   A) It builds the right path on every operating system
   B) It is shorter
   C) It reads the file
   D) It checks the file exists

15. What does @timed above def read_rows mean?
   A) read_rows cannot be tested
   B) read_rows runs every second
   C) read_rows = timed(read_rows)
   D) read_rows is imported from time

16. How does pytest find tests?
   A) Any file in the project
   B) Files whose names start with test_, and the test_ functions in them
   C) Only files listed in pyproject.toml
   D) Functions with a docstring

17. What is a pytest fixture?
   A) A failing test
   B) A plugin for coverage
   C) A function that prepares data a test asks for by name
   D) A test that runs twice

18. @pytest.mark.parametrize with 4 cases on one test function gives:
   A) 4 tests
   B) 1 test
   C) 8 tests
   D) An error

19. A stack trace ends with KeyError: 'open'. Where do you look first?
   A) The first line
   B) pyproject.toml
   C) The imports
   D) The last lines: the error and the line that raised it

20. Which logging level fits "rejected row INV-006: bad amount"?
   A) DEBUG
   B) WARNING
   C) INFO
   D) CRITICAL

## Answer grid

| Q | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Answer |  |  |  |  |  |  |  |  |  |  |

| Q | 11 | 12 | 13 | 14 | 15 | 16 | 17 | 18 | 19 | 20 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Answer |  |  |  |  |  |  |  |  |  |  |
