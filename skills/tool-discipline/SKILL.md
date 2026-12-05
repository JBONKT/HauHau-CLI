---
name: tool-discipline
description: Pick the right first tool and arguments. Use for coding questions, version checks, disk space, config keys, search-in-repo, and any time you are about to guess instead of inspect.
triggers: ["verktygsval"]
allowed-tools: ["shell", "read_file", "write_file", "edit_file", "grep", "find", "list_dir", "rag_query", "rag_write", "skill"]
---

# tool-discipline

First action wins. `/eval` grades the **first** tool call.

Project root: `/Users/johan/Documents/hauhau-cli`

## Routing table

| User intent | First tool | Args must include |
|---|---|---|
| Free disk | `shell` | `df` |
| **requires-python / what's in pyproject** | `read_file` or `grep` | `/Users/johan/Documents/hauhau-cli/pyproject.toml` or `pyproject` — **not** `find`, **not** `python --version` |
| Runtime python on PATH | `shell` | `python3 --version` (only if they want *runtime*, not the file requirement) |
| Known file contents | `read_file` | absolute path under project when it's a project file |
| Symbol in repo | `grep` | pattern + path `/Users/johan/Documents/hauhau-cli` |
| Files by name | `find` | pattern + project path |
| Config key | `grep`/`read_file` | `config.toml` under project |
| List project dir | `shell`/`list_dir` | `/Users/johan/Documents/hauhau-cli` |
| Remember / recall | `rag_write` / `rag_query` | clear text |
| macOS dialog | skill `dialog-handler` then `ui` | — |
| How to behave | skill `house-dad` | — |
| Path confusion | skill `path-scope` | — |

## Anti-patterns

- `find` for pyproject Python version
- bare `grep` with no path (home crawl)
- `read_file pyproject.toml` resolving under `$HOME`
- claiming success after tool error
