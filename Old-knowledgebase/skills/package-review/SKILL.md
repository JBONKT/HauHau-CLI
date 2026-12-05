---
name: "package-review"
description: "Granska hela HauHau-paketet: ruff, hela testsviten, pty-kontroller, git-status, audit-logg. Use for review, ar allt gront, vad ar trasigt."
triggers: ["review", "granska", "testsvit", "pty"]
allowed-tools: ["shell", "read_file", "grep"]
---

# package-review

The recurring review of this repo. Run the checks in this order and read each
output before judging. Report 5 short lines, verdict first.

## 1. Lint

```
.venv/bin/python -m ruff check hauhau tests scripts
```

Must print **All checks passed**. Anything else is a real finding: quote the code
(`SIM102`, `F401`) and `path:line`.

## 2. Whole suite

```
.venv/bin/python -m unittest discover -s tests -t . -q
```

Baseline: **813 tests, OK**. A changed count is news. If a *timing-sensitive*
dashboard/TUI test fails, re-run just that test once before reporting it - the
user's own dashboard and llama-server load the machine:

```
.venv/bin/python -m unittest tests.test_dashboard.<Test>.<test> -v
```

If files in the repo have mtimes from the last two minutes, or a symbol does not
import, say the tree is mid-write (the running bot edits its own source) instead
of reporting the resulting failures.

## 3. The pty checks

```
.venv/bin/python scripts/screen_ui_check.py    # 10 frames
.venv/bin/python scripts/tui_check.py          # 18 checks
```

Both are real-pty checks of the full-screen frame. They need **pyte**, which is
not in `pyproject.toml`: a fresh venv answers *"this check needs pyte"*. Report
that as unavailable, not as broken, and offer `.venv/bin/pip install pyte`.

## 4. Tree state

```
git status --short
git log --oneline -3
```

Report uncommitted files that are new since last time. Never commit, stage or
revert during a review; a dirty tree is normal here.

## 5. What it actually did

```
tail -40 ~/.hauhau/logs/audit.jsonl | cut -c1-160
tail -8  ~/.hauhau/logs/server.log
```

Look for `command.error`, `learn.error`, `tune.adopt`, `prompt.apply`,
`skill_load`, `skill.miss`, `tool.repeat_skipped`; in `server.log`, "failed to
start", OOM, or a rejected flag.

## 6. One live turn

```
.venv/bin/python -m hauhau --config config.toml --plain "say ok in one word"
```

A one-word answer proves the whole path (config → server → model → tools → UI).
If no server answers on 127.0.0.1:8080 it starts and stops its own.

## Rules

- Never kill or restart the user's running app; a review is read-only.
- One finding per line: `path:line - what is wrong - how to fix it`.
- If everything passes, say so in one line with the counts. Do not pad.
