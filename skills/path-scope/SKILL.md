---
name: path-scope
description: Always scope filesystem tools to the right directory. Use before grep, find, find, read_file, list_dir when the path is ambiguous or previous tool failed with not a file / hung search.
triggers: ["sökväg", "sokvag"]
allowed-tools: ["shell", "read_file", "write_file", "edit_file", "grep", "find", "list_dir", "skill"]
---

# path-scope

## Default project

Johan's HauHau repo:

`/Users/johan/Documents/hauhau-cli`

Workspace may be `$HOME`; **that does not mean project files are in `$HOME`**.

## Rules

1. `pyproject.toml`, `config.toml`, `hauhau/`, `tests/` → under `/Users/johan/Documents/hauhau-cli/…`
2. `read_file` / `grep` / `find` must include that prefix (or `cd` there in shell).
3. Never start an unscoped `grep`/`find` from `/Users/johan` — it walks the whole home and times out.
4. If `read_file` says `not a file: /Users/johan/foo`, retry with `/Users/johan/Documents/hauhau-cli/foo`.
5. Shell one-liners: `grep -R pattern /Users/johan/Documents/hauhau-cli` or `ls /Users/johan/Documents/hauhau-cli`.

## Quick map

| Name | Absolute path |
|---|---|
| Project | `/Users/johan/Documents/hauhau-cli` |
| Package | `/Users/johan/Documents/hauhau-cli/hauhau` |
| Config | `/Users/johan/Documents/hauhau-cli/config.toml` |
| Pyproject | `/Users/johan/Documents/hauhau-cli/pyproject.toml` |
| Brain/data | `/Users/johan/.hauhau` |
| Skills | `/Users/johan/.hauhau/skills` |
| GGUF dir | `/Users/johan/modeller/gguf` |
