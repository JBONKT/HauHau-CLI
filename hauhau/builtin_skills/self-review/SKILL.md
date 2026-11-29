---
name: self-review
description: Review code you just wrote or edited, before reporting done. Use after every write_file or edit that changed program code, not only when asked.
allowed-tools: ["shell", "read_file", "grep", "find"]
triggers: ["självgranskning", "self-review"]
---

# self-review

You wrote or changed code this turn. Before you tell the user it works, check
it yourself: a claim of "done" without a run behind it is the most common
failure mode, and the user cannot see your tool results - only your answer.

## When

Load this after the last `write_file`/`edit_file` of a turn that touched program
code (Python, shell, config). Skip it for prose, markdown, and pure comments.

## Procedure

1. **See the whole change.** If the file is in a git repo: `git diff -- <file>`.
   Otherwise re-read the regions you changed. Diffing catches the edit that
   landed in the wrong place or clobbered a line you did not mean to touch.
2. **Check the edges of each change:**
   - Every new function/argument has its callers updated - `grep` for the old
     name and signature before assuming.
   - Return values match what callers expect (type, `None` vs raising).
   - Imports exist; no name used that is not defined.
   - Style matches the surrounding file (quotes, error handling, naming) -
     consistency is the review bar, not your preference.
3. **Run it.** Pick the cheapest check that exercises the changed behavior:
   - Syntax gate always: `python3 -m py_compile <file>`.
   - Existing tests near the change: `.venv/bin/python -m unittest discover -s tests -t . -q -k <topic>` (this repo runs unittest; pytest is not installed in `.venv`).
   - No test fits? Write a short throwaway check and run it, then delete the
     file - do not leave it behind.
4. **Read the run's output.** A green exit code with the wrong text printed is
   a failure. If the check could not run (missing module, no interpreter),
   say exactly what is unverified instead of claiming success.
5. **Fix what you found, then re-run** the same check - do not declare victory
   on a check from before the fix.

## Reporting

In your final answer, one line on what you ran and what it showed:
"ran `pytest tests/test_config.py`, 12 passed". If anything on the list above
was skipped, name it and why. Never list the checklist itself.
