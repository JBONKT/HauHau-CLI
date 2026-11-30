---
name: omarchy
description: DHH's omakase Arch + Hyprland + Quickshell distro: the omarchy CLI, hotkey planes, themes, agent CLIs. Use when writing Hyprland configs or explaining an omarchy command.
triggers: ["omarchy", "hyprland", "arch", "quickshell"]
allowed-tools: ["shell", "read_file", "write_file", "edit_file", "grep", "find", "list_dir", "rag_query", "rag_write", "skill"]
---

# omarchy

Facts from omarchy.org/manual and the `basecamp/omarchy` README, checked 2026-11.
Omarchy is DHH's opinionated Linux: Arch for packages, Hyprland for tiling,
Quickshell for the bar and menu, everything preconfigured and themed (Neovim,
Chromium, Obsidian, LibreOffice, a Winamp-style player, TUIs like lazygit and
btop). It is MIT and installed by one script.

**This machine is macOS.** `omarchy` does not exist here - check `which omarchy`
before running it, and never present its commands as something you can execute
locally. What this skill is for: writing or explaining Hyprland/Omarchy configs,
answering questions about the manual, and porting habits between the two.

## The omarchy CLI

Everything the menu does is also a command - which is the point when an agent
works on your config:

```bash
omarchy                      # the command center: usage, common commands, groups
omarchy commands --all       # every command, --json for parsing, --check to verify
omarchy update               # Omarchy itself plus system packages (and the agents)
omarchy theme list | omarchy theme set <name>
omarchy font list
omarchy debug                # diagnostics, the first stop for a support log
omarchy menu summon appearance.theme   # open the menu at a path in its tree
omarchy menu toggle system | omarchy menu close
omarchy capture screenshot [smart|region|windows|fullscreen|scroll] [copy|save]
omarchy capture screenrecording --fullscreen --with-desktop-audio
omarchy capture text         # OCR a region
```

Groups are small and named for what they touch: `agent`, `audio`, `bar`,
`battery`, `bluetooth`, `branch`, `branding`, `brightness`, `capture`, `channel`,
`clipboard`, `cmd`, `config`, `debug`, and more. Every group and every command
answers `--help`.

Treat `omarchy commands --all --json` as the source of truth for a given
version; the list above is a sample, not a contract, and releases rename things.

## Hotkeys: planes, not a list

Each modifier plane has exactly one job, so you can guess where something lives:

| Plane | What lives there |
|---|---|
| `Super` | the system: windows, workspaces, layouts, core menus |
| `Super + Shift` | apps (browser, mail, editor) |
| `Super + Ctrl` | panels and system menus (audio, network, capture) |
| `Super + Ctrl + Alt` | quick actions and notices (time, battery, screenshot) |
| `Super + Alt` | a *variant* of the same thing - never something unrelated |

Core chords worth knowing: `Super + Space` Omarchy menu, `Super + Alt + Space`
app grid, `Super + K` lists every binding on *your* machine (the only reference
that cannot go stale), `Super + Escape` system menu, `Super + Return` terminal,
`Super + W` close, `Super + T` toggle tiling/floating, `Super + F` full screen,
`Super + 1..4` workspaces, `Super + Ctrl + T` theme picker, `Super + Ctrl + W`
background, `Super + Ctrl + L` lock.

When adding a binding, follow the rules that are written down: pick the plane
from what the action *does*, then pick a free key; do not move an existing
hotkey to make room; use `Alt` only for the variant form. Bindings live in
`~/.config/hypr/bindings.lua` (Lua config in current releases, not `.conf`), and
`omarchy_default_bindings = false` / `omarchy_preinstalled_bindings = false` let
you start from a blank or a core-only map.

## Themes

One `omarchy theme set` restyles the desktop, terminal, Neovim, btop, Chromium,
the bar, menu, notifications, OSD and lock screen together. Shipped set includes
Tokyo Night, Catppuccin (+ Latte), Gruvbox, Everforest, Kanagawa, Nord, Rose
Pine, Flexoki Light, Lumon, Miasma, Hackerman, Matte Black, Vantablack,
Ristretto, Retro 82, Jade Horse, White, Ethereal. Themes also have unlock
screens. A theme is files - copy one and edit it rather than patching the theme
engine.

## Agents inside Omarchy

`omarchy` ships the coding-agent CLIs (`claude`, `codex`, `opencode`, `agy`,
`amp`, `copilot`, `crush`, `cursor-agent`, `devin`, `grok` = **Grok Build**,
`qwen`, `kimi`, `muse`, `pi`) and installs most of them through mise,
lazily on first launch, rechecking a release at most every four hours. `omarchy
update` updates the ones it manages; an agent's own `update` subcommand does not
touch the mise install. `ori` runs the other harnesses against OpenRouter.

## Habits worth porting to this Mac

- **One command center over scattered scripts**: `omarchy <group> <command>
  --help` beats remembering paths. HauHau's own `/help`, `/tools`, `/skills`
  are the same instinct.
- **Discoverable bindings**: `Super + K` generates the list from the live
  config. HauHau's `f1` / `:hjälp` does the same for its keys - keep it generated,
  never a hand-written list that drifts.
- **Opinionated defaults, editable files**: Omarchy chooses for you and expects
  you to change the choice, not assemble from nothing. When you set something up
  for this user, pick a sane default, say what it is, and leave the file editable.
- **Themes as one switch**: one setting should restyle the whole surface. If a
  HauHau UI change is cosmetic, put the colours in one place (`hauhau/ui.py`
  constants) instead of per-widget literals.
- **Verify with the thing itself**: Omarchy's `--check` and `omarchy debug`, like
  this repo's `scripts/*_check.py`, mean "prove it", not "it looks fine".
