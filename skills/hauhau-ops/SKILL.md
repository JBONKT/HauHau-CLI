---
name: hauhau-ops
description: "HauHau sjalv: start, interface, data, loggar, config, /model /tune /eval. Use for starta boten, loggar."
triggers: ["hauhau", "boten", "dashboard", "tune", "loggar"]
allowed-tools: ["shell", "read_file", "write_file", "grep"]
---

# hauhau-ops

Project root: `/Users/johan/Documents/hauhau-cli` · config: `config.toml` there · data: `~/.hauhau`.

## Starting it

```
hauhau                     # full-screen chat (installed shim on PATH, ~/.local/bin/hauhau)
hauhau --tui               # widget dashboard
hauhau --plain             # streaming REPL, no full screen
hauhau "fråga"             # one turn and exit
hauhau --confirm           # ask before every shell command
hauhau --resume            # continue the last session
```

The shim is `exec "/Users/johan/Documents/hauhau-cli/.venv/bin/python" -m hauhau --config
"/Users/johan/Documents/hauhau-cli/config.toml" "$@"` - after moving the repo, re-run
`scripts/setup.sh` to rewrite it.

## Where things are

| Thing | Path |
|---|---|
| Config | `/Users/johan/Documents/hauhau-cli/config.toml` |
| Brain (memories) | `~/.hauhau/brain/brain.db` |
| Audit log (every tool, shell, config change) | `~/.hauhau/logs/audit.jsonl` |
| llama-server output | `~/.hauhau/logs/server.log` |
| Sessions | `~/.hauhau/sessions/` |
| Journal (mail, calendar, reminders, messages) | `~/.hauhau/journal/` |
| Skills | `/Users/johan/Documents/hauhau-cli/skills/<name>/SKILL.md` (built-ins ship in `hauhau/builtin_skills`) |
| Prompt evolution | `~/.hauhau/evolve/` |
| Snapshots before file writes | `<data_dir>/snapshots/` |

## Slash commands worth knowing

`/help` (all), `/model` (list/switch GGUF), `/tune` (benchmark and adopt parameters),
`/eval` (14-task self-check, prints score), `/mem` (memories), `/learn` (distil this
session into lessons), `/skills` (list, details, reload), `/audit [n]`, `/perf`,
`/agenda`, `/journal`, `/sync`, `/config`, `/version`.

## Backend

`manage_server = true` in `[model]` means HauHau starts and owns `llama-server` on
`http://127.0.0.1:8080`. Restarting is the only way to abort an in-flight generation;
`ensure()` reuses a healthy server instead. A server someone else started cannot be
restarted from inside - it must be stopped by its owner.

Check it: `curl -s -m 3 http://127.0.0.1:8080/health` → `{"status":"ok"}`.

## Checks

```
.venv/bin/python -m ruff check hauhau tests scripts
.venv/bin/python -m unittest discover -s tests -t . -q
.venv/bin/python scripts/screen_ui_check.py   # needs pyte
.venv/bin/python scripts/tui_check.py         # needs pyte
```

## Rule

Do not kill or restart a HauHau the user is running unless asked - a dashboard on their
terminal dies with it. Read `audit.jsonl` to see what it did; it is append-only JSON per
line (`ts`, `session`, `event`, plus fields).
