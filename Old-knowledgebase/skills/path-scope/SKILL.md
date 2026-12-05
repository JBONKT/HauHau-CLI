---
name: path-scope
description: Always scope filesystem tools to the right directory. Use before grep, find, find, read_file, list_dir when the path is ambiguous or previous tool failed with not a file / hung search.
triggers: ["sökväg", "sokvag"]
allowed-tools: ["shell", "read_file", "write_file", "edit_file", "grep", "find", "list_dir", "skill"]
---

# path-scope

## Default project

Johan's HauHau repo:

`/Users/johan/HauHau-CLI`

Workspace may be `$HOME`; **that does not mean project files are in `$HOME`**.

## Rules

1. `pyproject.toml`, `config.toml`, `hauhau/`, `tests/` → under `/Users/johan/HauHau-CLI/…`
2. `read_file` / `grep` / `find` must include that prefix (or `cd` there in shell).
3. Never start an unscoped `grep`/`find` from `/Users/johan` — it walks the whole home and times out.
4. If `read_file` says `not a file: /Users/johan/foo`, retry with `/Users/johan/HauHau-CLI/foo`.
5. Shell one-liners: `grep -R pattern /Users/johan/HauHau-CLI` or `ls /Users/johan/HauHau-CLI`.

## Quick map

| Name | Absolute path |
|---|---|
| Project | `/Users/johan/HauHau-CLI` |
| Package | `/Users/johan/HauHau-CLI/hauhau` |
| Config | `/Users/johan/HauHau-CLI/config.toml` |
| Pyproject | `/Users/johan/HauHau-CLI/pyproject.toml` |
| Brain/data | `/Users/johan/.hauhau` |
| Skills | `/Users/johan/.hauhau/skills` |
| GGUF dir | `/Users/johan/modeller/gguf` |
