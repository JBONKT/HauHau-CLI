---
name: python-project
description: "Python-repot: .venv/bin/python, unittest, ruff, pip, profilering. Use for kor test, lint, import-fel."
triggers: ["python", "unittest", "venv", "pip", "testerna", "tester", "kör tester", "lint", "ruff"]
allowed-tools: ["shell", "read_file", "write_file", "edit_file", "grep"]
---

# python-project

## Interpreter

Always `.venv/bin/python` inside a project; `python3` on PATH is Homebrew 3.15 and has
none of the project's packages.

```
/Users/johan/Documents/hauhau-cli/.venv/bin/python --version      # 3.15.x
.venv/bin/python -c "import rich, textual; print('ok')"
```

A bare `python` or `python3` with "ModuleNotFoundError: hauhau" means the wrong
interpreter, not a broken install.

## This repo's checks (run from the repo root)

| Need | Command |
|---|---|
| Lint | `.venv/bin/python -m ruff check hauhau tests scripts` |
| All tests | `.venv/bin/python -m unittest discover -s tests -t . -q` |
| One test | `.venv/bin/python -m unittest tests.test_agent.TestTurnIntegrity -v` |
| Install a dev tool | `.venv/bin/pip install pyte` |
| Full-screen pty check | `.venv/bin/python scripts/screen_ui_check.py` (needs `pyte`) |
| TUI pty check | `.venv/bin/python scripts/tui_check.py` (needs `pyte`) |

`pyte` is *not* in `pyproject.toml`; a fresh venv cannot run the two `*_check.py`
scripts until it is installed. Say that instead of reporting the scripts as broken.

## One-off scripts

- Quote it, do not escape it: `python - <<'PY' ... PY` keeps `$` and `\` literal.
- `python -m json.tool file.json` pretty-prints; `jq` is installed for shell pipelines.
- Crash with no traceback? `python -X faulthandler -m hauhau …` prints where.
- Slow? `python -m cProfile -s cumtime script.py | head -20`. For a single expression,
  `python -m timeit -s 'import x' 'x.f()'`.

## Editing

Read the file before editing it in the same session, and match its line length (this
repo is ruff-clean at 100 columns). After an edit run the narrowest check that can
fail: the module's own test first, then the full suite.

## Pitfalls seen here

- A `ResourceWarning` for an unclosed file in a test is a real leak, not noise.
- `assertEqual` on a float needs `assertAlmostEqual`.
- Mutating a dataclass default (`[]`) is shared across instances; use `field(default_factory=list)`.
