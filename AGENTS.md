# AGENTS.md

This file provides guidance to WARP (warp.dev) when working with code in this repository.

## What this repo is

HauHau is a **local-only** conversational CLI agent: a GGUF model via `llama.cpp` (`llama-server`), native OpenAI-style tool calling, SQLite+FTS5 memory, optional macOS journal sync, and Agent Skills (`SKILL.md`). No cloud APIs, no torch/chromadb. Package name `hauhau`; entry points `hauhau` and `ralph` (persona wrapper).

Python **≥ 3.11**. Core deps: `rich`, `prompt_toolkit`. Optional: `textual` (`tui` extra). Lint: `ruff` (`dev` extra).

Runtime state lives under **`~/.hauhau`** (or `--data-dir`), never in the repo: brain DB, journal, audit JSONL, sessions, evolve prompts, server log, snapshots. Repo `config.toml` is the checked-in defaults (often machine-specific GGUF paths).

## Setup

```bash
./scripts/setup.sh                    # venv, pip install -e '.[dev,tui]', ~/.local/bin/hauhau launcher
# or manual:
python3 -m venv .venv
.venv/bin/pip install -U pip
.venv/bin/pip install -e '.[dev,tui]'
```

Prerequisites: `llama-server` on PATH (or `[model] llama_server` absolute path), a local `.gguf` at `[model] gguf` (or `HAUHAU_GGUF` / `--model`).

Smoke (no/full model):

```bash
.venv/bin/python -m hauhau --help
.venv/bin/python -m hauhau --plain --profile    # hardware + recommended flags
.venv/bin/python -m hauhau --plain "Reply with exactly: hauhau-ok"   # starts managed llama-server
```

## Commands (build / lint / test)

CI (`.github/workflows/test.yml`) and local development use the same gates:

```bash
.venv/bin/ruff check hauhau tests scripts
.venv/bin/python -m unittest discover -s tests -t .
```

There is **no pytest** in this project; tests are stdlib `unittest`.

### Single test / subset

```bash
# One module
.venv/bin/python -m unittest tests.test_agent -v

# One class / method
.venv/bin/python -m unittest tests.test_agent.TestToolLoop -v
.venv/bin/python -m unittest tests.test_agent.TestCompression.test_long_conversation_is_summarised -v

# Pattern
.venv/bin/python -m unittest discover -s tests -t . -k compress -v
```

### UI / integration scripts (not in CI unittest)

```bash
.venv/bin/pip install pyte   # for screen_ui_check
.venv/bin/python scripts/screen_ui_check.py   # full-screen layout via pty + pyte
.venv/bin/python scripts/tui_check.py         # Textual dashboard checks
.venv/bin/python scripts/term_check.py        # HauTerm widget checks (no model)
.venv/bin/python scripts/bench.py             # performance-oriented checks when used
.venv/bin/python scripts/journal_sync.py --status
.venv/bin/python scripts/nudge.py --dry-run   # idle nudge into Terminal tab (macOS)
```

### Run the app while developing

```bash
.venv/bin/python -m hauhau --plain
.venv/bin/python -m hauhau --plain --no-server --server-url http://127.0.0.1:8080
.venv/bin/python -m hauhau --config /path/to/config.toml --data-dir /tmp/hauhau-dev
ralph …   # same CLI with HAUHAU_PERSONA=ralph
```

Ruff: `line-length = 120`, `target-version = py311`, select E/F/W/I/UP/B/SIM/C4/PIE/RUF (`pyproject.toml`). `ruff check` is the only style gate (line wrapping in source may be tighter than 120 cosmetically).

## Architecture (big picture)

```
User → UI layer → cli.Runtime / Repl → agent.Agent (tool loop)
                      ↓                    ↓
                 config + profiler    tools.Registry + skills + brain + journal
                      ↓                    ↓
                 server.ServerManager → llm.LlamaClient → llama-server (GGUF)
                      ↓
                 audit.jsonl, sessions, evolve/
```

| Area | Where | Role |
|------|--------|------|
| CLI / slash commands / wiring | `hauhau/cli.py` (`Runtime`, `Repl`, `main`) | Builds config, server, brain, registry, agent, UI; slash commands (`/eval`, `/tune`, `/learn`, `/sync`, …) |
| Tool loop | `hauhau/agent.py` | System prompt assembly, native tool calls, autonomy nudges, context compression, max_steps final prose-only call, session transcript |
| LLM client | `hauhau/llm.py` | OpenAI-compatible HTTP to `llama-server`; SSE streaming; `enable_thinking`; tool-arg JSON sanitation |
| Server lifecycle | `hauhau/server.py` | Spawns/stops/restarts managed `llama-server`; reuses existing URL; slot KV on disk under data_dir only |
| Config | `hauhau/config.py` | Typed TOML load/save, clamps, GGUF discovery (`GGUF_SEARCH_DIRS`) |
| Hardware | `hauhau/profiler.py` | Probe + recommended n_ctx/threads/Metal/extra_args |
| Tools | `hauhau/tools/` | `build_registry()` composes shell, files, search, web, computer, jobs, ui, memory, journal, skills |
| Brain | `hauhau/brain/` | SQLite+FTS5 store, optional embeddings, learn/distill, mind/CORE long-term |
| Journal | `hauhau/journal.py` + `ingest.py` | Durable mail/messages/calls/calendar/reminders (not decaying memory) |
| Skills discovery | `hauhau/skills.py` | SKILL.md scan order + keyword router (`off`/`hint`/`load`) |
| Ralph loop | `hauhau/ralph/` | Failure classify, retry budgets, session learning, extra rules when persona is Ralph |
| Self-measure | `hauhau/evolve/` | `/eval` suite, `/tune` hill-climb (allowlisted knobs), `/evolve` gated prompt versions |
| UIs | `ui.py` (stream/rich), `tui.py` (fullscreen), `dashboard.py`/`term.py` (Textual), `bank.py` (`--bank`) | Same agent behind different frontends |

**Tool loop invariants** (do not break lightly): after `agent.max_steps`, tools are withheld so the turn ends in prose; context trim only at `user` boundaries (never split `tool_calls` from `tool` results); crashed tools become failed tool results, not failed turns; truncated tool calls at `max_tokens` are not executed; autonomy nudges are ephemeral (not stored in history); prompt-injected memory does **not** count as memory “use” (only deliberate recall / merge does — affects `/prune`).

**Memory vs journal**: brain = distilled lessons with decay/dedupe; journal = full records, idempotent `(source, external_id)`, never decays. Tools: `rag_*` / memory vs `journal_search` / `agenda` / `brief`.

**Skills load order** (first name wins): `skills.dirs` in config → workspace `skills/` → `~/.hauhau/skills` → `hauhau/builtin_skills/`. Only name+description sit in the prompt; body via `skill` tool. Repo `skills/` is user/project procedures; package data ships built-ins.

**Safety model**: default auto-run (`shell_confirm = false`); denylist is a speed bump (normalization before match; shell indirection can bypass). Real gate is `--confirm` / `shell_confirm`. Shell timeout kills process group. `web_fetch` SSRF guards + content-as-data. File tools resolve relative to workspace; writes snapshot under `~/.hauhau/.snapshots`. Audit: `~/.hauhau/logs/audit.jsonl`.

**Config / M1 8 GB**: shipped profile targets ~8k `n_ctx`, 4 threads, full Metal, `-np 1`, flash-attn on. Do not casually raise `n_ctx` into tens of thousands on 8 GB unified memory (known thrash). `agent.context_budget_tokens` and `generation.max_tokens` must fit under `n_ctx` with prompt overhead. Tuner refuses `n_ctx` below `ctx_floor()`; only allowlisted `extra_args` tokens. Active evolved prompt in `<data_dir>/evolve/prompts` **wins over** `config.toml` personality at startup.

**Design assumptions baked into code**: native tools API (no ReAct parser); keyword brain works without embeddings (`embeddings_url` empty); thinking off by default because it eats the token budget; no soak-test automation yet.

## Extending the system

- **New tool**: module under `hauhau/tools/` with `build(cfg, audit, …)` returning `Tool`s; register in `tools/__init__.py:build_registry`. Schema is the model contract. Add/adjust `tests/test_tools.py` (or dedicated module).
- **New skill**: folder with `SKILL.md` (YAML `name`, `description`; optional `triggers`, `allowed-tools`) under `skills/`, data dir, or `builtin_skills/`.
- **New slash command**: `cmd_*` on `Repl` in `cli.py` + map in `handle` + help in `ui.py` `COMMANDS`.
- **Eval tasks**: `hauhau/evolve/suite.py` — behaviour/tool-routing, not factual knowledge.

## Docs map (not loaded at runtime)

- `README.md` — install, usage, M1 profile, how-it-works, slash commands, evolve
- `docs/agent/` — blueprint, gap lists, memory notes (Swedish/English design notes)
- `docs/verification/` — dated measurement claims referenced by README
- `docs/bil/` — unrelated car research; ignore for agent product work
- `Old-knowledgebase/` — archived copies; prefer live `docs/` + code

## Operational gotchas

- Managed server: first turn starts `llama-server`; normal exit stops it. Hard kill can leave orphans → `pkill llama-server`. Logs: `~/.hauhau/logs/server.log`.
- `--version` / `-V` short-circuits before heavy imports (`__main__.py`).
- Prefer `--plain` for scripts/CI stdout. Full-screen default on real tty.
- Unit tests mock backends extensively (`tests/test_main.py` FakeBackend pattern); live model checks are manual/scripts, not required for CI green.
- `config.local.toml` is gitignored for local overrides if used; do not commit machine GGUF secrets paths unnecessarily in shared branches if policy prefers generic defaults.
