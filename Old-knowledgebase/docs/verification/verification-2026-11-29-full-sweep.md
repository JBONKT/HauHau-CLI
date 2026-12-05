# Verification — full error sweep (2026-11-29)

Machine: Apple M1, 8 GB unified memory, Metal, `llama-server` (Homebrew).
Model: `Gemma-4-E2B-Uncensored-HauhauCS-Aggressive-Q4_K_P.gguf` (~3.2 GB).
Config: repo `config.toml`. Working tree: ~20 modified files (in-progress user
work, left untouched) plus new builtin skills (`security-review`, `self-review`)
and `docs/` research notes.

## Summary

No code errors found. Six independent error-hunt passes, all green after one
environment correction (run the suite with `.venv/bin/python`, not system
`python3` — the latter lacks `prompt_toolkit` and produced 6 import errors that
are environment, not code).

## Test suite

```text
.venv/bin/python -m unittest discover -s tests -q
Ran 936 tests in ~59s
OK
```

| Pass | Condition | Result |
|---|---|---|
| 1–2 | plain | 936/936 OK |
| 3 | `PYTHONHASHSEED=1` | 936/936 OK |
| 4 | `PYTHONHASHSEED=99` | 936/936 OK |
| 5 | `-W error::DeprecationWarning -W error::FutureWarning` | 936/936 OK |

No flakiness and no ordering/hash dependence across passes.

## Static checks

| Check | Result |
|---|---|
| `ruff check .` (enforced lint, pyproject select incl. E/F/W/I/UP/B/SIM/C4/PIE/RUF) | All checks passed (ruff 0.17.6) |
| `compileall hauhau scripts tests` | exit 0 |
| Import of every module via `pkgutil.walk_packages` | no import errors |

## Live end-to-end

| Check | Result |
|---|---|
| `hauhau --help` | exit 0 |
| `hauhau --profile` | exit 0 |
| One-shot live model (`hauhau --plain "Reply with exactly: hauhau-ok"`) | answered `hauhau-ok`, exit 0 |
| Process hygiene | no orphaned `llama-server` after exit |

## UI scripts

| Script | Result |
|---|---|
| `scripts/screen_ui_check.py` (pyte, stub server) | all PASS |
| `scripts/term_check.py` (pty) | 13/13 checks passed |

## Known non-issues (deliberately not "fixed")

- **`ruff format --check` wants to reformat ~46 Python files.** Cosmetic only:
  ruff would unwrap calls the codebase deliberately wraps at ~88 columns while
  configured `line-length = 120`. `ruff check` (the CI gate) is clean. A repo-
  wide reformat was skipped on purpose: it would entangle formatting noise into
  ~20 files with uncommitted user work. If wanted, run
  `.venv/bin/python -m ruff format .` in a clean tree.
- **System `python3` (3.15.2, Homebrew) lacks `prompt_toolkit`** and other
  runtime deps; tests must run from `.venv` as `setup.sh` prescribes.

## Conclusion

Green across test, warnings, lint, syntax, import, UI and live-model classes.
Suite grew 813 → 936 tests since the 2026-11-27 verification, still OK.
