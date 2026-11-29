---
name: security-review
description: Review HauHau's own Python code for security issues - command injection, SQL, path handling, subprocess/AppleScript sinks, secrets. Use when auditing hauhau/ after changes or on request.
allowed-tools: ["shell", "read_file", "grep", "find"]
triggers: ["sårbarhet", "injection", "sqli", "säkerhetsgranskning", "security"]
---

# security-review

How to audit this codebase. HauHau is a local, single-user CLI agent on macOS:
it already runs shell commands and reads files as the user, so the review
question is never "can the agent do X" but "can untrusted input make the agent
do something the user did not choose, or escape its intended limits".

## Known accepted risks (do not re-report as findings)

- `shell_confirm = false` by default: every command auto-runs. Documented in
  `hauhau/tools/shell.py`; changing it is a product decision, not a bug.
- The shell denylist (e.g. `rm -rf`) is a speed bump, not a sandbox -
  `X=rm; $X -rf /` defeats it. Escalation is containment changes.
- File tools resolve paths with `expanduser` and no workspace containment: the
  agent reads/writes anywhere the user can, by design.
- AppleScript in `hauhau/ingest.py` interpolates values that the module casts
  itself (`cfg_value()` and the `int(...)` in `fetch_mail`/`fetch_calendar`);
  `config.py` does not cast journal numbers, so a new interpolation must cast
  at the call site before it reaches the script.

## Sinks to check on every review

1. **Subprocess / osascript** - `grep -rn "subprocess\|osascript\|Popen" hauhau/`
   For each call: are interpolated values `int()`-cast, config-sourced, or
   JSON-escaped (see `hauhau/tools/ui.py`, which does it right)? Shell
   metacharacters in a `format`/f-string that reaches `bash -lc` is critical.
2. **SQL** - `grep -rn "execute\|executemany" hauhau/`. F-strings into SQL are
   only acceptable when the interpolated part comes from an internal allowlist
   (`brain/store.py` ALTER TABLE) or a `",".join("?" * n)` placeholder list.
   User- or model-supplied strings must always be bound parameters.
3. **Path handling** - new file tools must use the `_resolve()` helper in
   `tools/files.py`; a second ad-hoc path join that skips it invites divergence.
4. **Network** - nothing under `hauhau/` listens on a socket: `server.py` is a
   manager for the llama-server it spawns (host/port parsed at `server.py:40`)
   and `dashboard.py` is a TUI. The surface is `model.server_url` and whatever
   the helper scripts under `scripts/` start. A bind to `0.0.0.0` or a
   non-loopback host there is critical.
5. **Secrets** - keys come from `config.toml` / env (`config.py`, `llm.py`).
   Never write them to `journal.py` logs, `brain/` stores, or persisted
   sessions (`agent.py` session JSON).

## The local threat models, in priority order

- **Untrusted content reaching a tool**: web pages, emails (ingest), chat logs,
  or fetched files whose text flows into a model tool call. Check the chain
  content → model output → tool arguments for injection amplification.
- **Config as trust boundary**: `config.toml` is user-owned, but values reach
  subprocess argv (`server.py` spawns llama-server) and tool constructors.
  New config fields need the same type checks and clamps `config.py` applies.
- **Prompt-injected instructions vs. skills**: skills (`hauhau/skills.py`)
  are trusted local files. Model-generated text must never be parsed as a
  skill or written into `builtin_skills/` or `~/.hauhau/skills`.

## Procedure

1. `grep` the sink classes above; read each hit with ~20 lines of context.
2. Trace inputs to each hit: user, model, config, or repo-internal. Repo-
   internal allowlisted values are fine; model- or content-derived strings
   must be escaped, cast, or parameterized.
3. Check `evolve/tune.py` set_value stays on the TUNABLE allowlist + RANGES
   bounds whenever a new tunable is added.
4. Verify tests still pass: `.venv/bin/python -m unittest discover -s tests -t . -q`
   (pytest is not installed in `.venv`).
5. Report each finding with file:line, the untrusted source, the sink, and the
   smallest fix. Rate: critical = untrusted input → shell/SQL/network;
   high = trust boundary crossed (config/skills/sessions); low = defense-in-depth.
