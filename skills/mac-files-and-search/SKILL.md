---
name: mac-files-and-search
description: "Hitta filer och text: mdfind, mdls, grep -R, find, du, stat, trash (inga rg/fd/bat). Sok fil, diskhog."
triggers: ["mdfind", "mdls", "spotlight"]
allowed-tools: ["shell", "read_file", "write_file", "edit_file", "grep", "find", "list_dir"]
---

# mac-files-and-search

## What is installed here

Present: `grep`, `find`, `mdfind`, `mdls`, `jq`, `trash`, `lsof`, `nc`, `dig`,
`traceroute`, `rsync`, `ditto`, `gh`, `pipx`.
**Absent** (do not call them): `rg`, `fd`, `bat`, `tree`, `watch`, `htop`, `uv`,
`node`, `npm`, `docker`, `ffmpeg`, `tldr`, `shellcheck`.

`grep -R` and `find` are the search tools on this box.

## Locating

| Need | Command |
|---|---|
| File by name, whole disk (Spotlight) | `mdfind -onlyin ~ 'kMDItemFSName == "pyproject.toml"'` |
| Recently modified docs | `mdfind -onlyin ~/Documents 'kMDItemFSName == "*.md" && kMDItemFSContentChangeDate >= $time.today(-7)'` |
| Metadata of one file | `mdls -name kMDItemContentType -name kMDItemFSSize ~/.zshrc` |
| Text in a repo (always scope it) | `grep -rn --include='*.py' 'pattern' /Users/johan/Documents/hauhau-cli` |
| Filenames under a tree | `find /Users/johan/Documents/hauhau-cli -name '*.toml' -maxdepth 2` |
| Newest 10 files in a dir | `ls -lt /Users/johan/Documents/hauhau-cli \| head -11` |

`mdfind` is fast and indexed; it misses files created seconds ago and anything under
`~/Library` some of the time. `find` is exact but slow - **never** start it at
`/Users/johan`; pass the project or home subfolder.

## Sizing and inspecting

| Need | Command |
|---|---|
| Folder size | `du -sh ~/modeller/gguf` (4.2G here) |
| Biggest children | `du -sh ~/modeller/* \| sort -h \| tail -5` |
| Free space | `df -h /` |
| Permissions + size + name | `stat -f '%Sp %z %N' config.toml` |
| Extended attributes | `xattr -l file` |
| Line count | `wc -l file` |

## Changing files safely

- Trash, not `rm`: `trash <path>` (macOS `trash` takes paths only; it has no
  `--version` and no `-f`).
- Copy a tree with metadata: `ditto src dst`; sync with `rsync -a --delete src/ dst/`
  (trailing slash on the source matters).
- `cp -R` follows symlinks differently than `ditto`; prefer `ditto` for app bundles.

## Anti-patterns

- Bare `grep pattern` or `find .` from `$HOME` - walks the whole disk, times out.
- `tree`, `rg`, `bat`, `fd` - not installed, the call fails and the turn is wasted.
- Reading a 100 MB file with `read_file` - pass `offset`/`limit`, or `shell` with
  `sed -n '1,80p'`.
