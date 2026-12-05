---
name: grok-build-cli
description: Patterns from xAI's Grok Build / grok-cli terminal agent - headless flags, step-event JSON, hooks, sub-agents, skills folders. Use when asked to make HauHau behave like Grok CLI or Warp, or to port one of its features.
triggers: ["grok"]
allowed-tools: ["shell", "read_file", "write_file", "edit_file", "grep", "find", "list_dir", "rag_query", "rag_write", "skill"]
---

# grok-build-cli

Reference, not an install. Facts below come from the `superagent-ai/grok-cli`
README and xAI's Grok Build, checked 2026-11. It is a community project (MIT,
TypeScript on Bun with an OpenTUI React interface) and not affiliated with xAI.

## The surface it exposes

```bash
grok                                   # interactive TUI
grok -d /path/to/repo                  # pick the project directory
grok --prompt "run the tests and summarize failures"
grok -p "show me package.json" --directory /path --max-tool-rounds 30
grok -p "summarize the repo state" --format json
grok -p "review the repo overnight" --batch-api     # delayed, cheaper
grok --verify                          # builds, boots and smoke-checks the app
grok --session latest | -s <id>        # continue a saved conversation
grok models | grok update | grok uninstall --dry-run
grok daemon --background               # keeps recurring schedules alive
grok telegram-bridge                   # remote control without the TUI
```

`--format json` is the part worth copying: a newline-delimited stream of
semantic step events (`step_start`, `text`, `tool_use`, `step_finish`, `error`)
instead of prose. Anything scriptable needs that seam - scraped text is not an
API.

## Inside the agent

| Piece | How Grok does it | What it buys |
|---|---|---|
| Sub-agents | Foreground `task` delegation (explore, general, computer, vision, verify) plus background `delegate` for read-only deep dives | Parallel research without flooding the main context |
| Custom agents | `subAgents` in `~/.grok/user-settings.json`; names cannot reuse `general`, `explore`, `vision`, `verify`, `computer` | Named reviewers with their own model and instruction |
| Skills | `SKILL.md` under `.agents/skills/<name>/` (project) or `~/.agents/skills/` (user); `/skills` lists | Procedural knowledge loaded on demand |
| Hooks | `PreToolUse`, `PostToolUse`, `PostToolUseFailure`, `UserPromptSubmit`, `SessionStart/End`, `Stop/StopFailure`, `SubagentStart/Stop`, `PreCompact/PostCompact`, … JSON on stdin, JSON on stdout, **exit 2 blocks the action** | Policy and lint gates instead of prompt begging |
| MCPs | `mcpServers` in `.grok/settings.json`, `/mcps` in the TUI | Extra tools without touching the agent loop |
| Instructions | `AGENTS.md` merged from the git root down to cwd, `AGENTS.override.md` wins per directory | One file per scope |
| Permissions | Per-tool approval in the TUI, `--verify` sandbox for the risky part | Trust where it is cheap, ask where it is not |
| Desktop control | `computer` sub-agent over accessibility snapshots: snapshot → refs (`@e1`) → action → snapshot; macOS needs Accessibility for the terminal | Screen work without pixel guessing |

## Mapping onto HauHau (this repo)

HauHau already has the bones; borrow the interface, not the implementation.

| Grok CLI | HauHau today | If asked to close the gap |
|---|---|---|
| `grok -p … --format json` | one-shot `hauhau "…"` prints prose | add a `--format json` that emits the same step events from `Agent.run_turn` |
| `--session latest` | `hauhau --resume` | already equivalent; match the flag name only if the user wants it |
| `SKILL.md` folders | `hauhau/skills.py` + `hauhau/tools/skills.py`, `~/.hauhau/skills/<name>/SKILL.md` | same idea, different path - do not mix the two folders up |
| Hooks with exit 2 = block | denylist + `shell_confirm` in `hauhau/tools/shell.py` | a hook list would go where `_refusal()` decides |
| `computer` sub-agent | `ui` tool (AppleScript/System Events) | the `ui` tool is the equivalent; keep its `allowed-tools` hint |
| `/verify` | `.venv/bin/python -m unittest discover -s tests -t . -q`, `scripts/*_check.py` | this repo's verification is its own suite - never substitute "it imports" |
| Sub-agents | `tools.agents` in Vibe, not in HauHau | a HauHau sub-agent is a new tool returning a summarized result |

## Rules

- Do not claim `grok` is installed here. Check `which grok` before quoting it as
  a local command, and never invent a flag: the list above is the whole surface
  this skill vouches for.
- When implementing one of these features in HauHau, follow the repo's own
  patterns (reviewed in `AGENTS.md`/README): config in `hauhau/config.py`, tools
  in `hauhau/tools/`, tests in `tests/`, and a `scripts/*_check.py` if it is a
  UI seam. Then run the suite - ruff plus unittest - before saying it works.
- The parts worth stealing, in order: the step-event stream, the hook exit-code
  contract, skills-as-folders, and one long-lived shell with real blocks.
  The parts to skip: subscriptions, media generation, phone pairing - they need
  a hosted API this machine does not have.
