---
name: mac-automation
description: "Styr macOS: open -a, shortcuts run, defaults, osascript, caffeinate, pbcopy. Use for oppna app, automation."
triggers: ["osascript", "shortcuts", "pbcopy", "caffeinate", "applescript"]
allowed-tools: ["shell", "read_file"]
---

# mac-automation

Every command below was run on this Mac. Permission-gated ones are marked - when they
fail, the reason is a macOS toggle, not a syntax error.

## Apps and windows

| Need | Command |
|---|---|
| Open a file or URL in its app | `open report.pdf` · `open https://example.com` |
| Open/focus an app | `open -a Calendar` |
| Start an app hidden, no focus stolen | `open -gja Mail` |
| Is it running | `pgrep -qx Mail && echo running` |
| Quit politely | `osascript -e 'tell application "Mail" to quit'` |

`open -gja` succeeds whether or not the app was already running, so it is the right
first step before AppleScript against Mail, Calendar or Reminders. `tell application X
to launch` answered **-600** on this machine even when it worked, so prefer `open -gja`.

## Shortcuts (installed: three VPN automations)

```
shortcuts list                     # "Anslut VPN när wifi kopplas bort" …
shortcuts run "Wifi-automatisering för SPACEX"
```

Run one by its exact Swedish name; quote it. `shortcuts run` prints the shortcut's
output, so it is also a way to trigger anything Johan automated before.

## Settings

```
defaults read com.apple.dock autohide       # 1 = auto-hide on
defaults write com.apple.dock autohide -bool false && killall Dock
```

`defaults` changes are immediate for the app only after it re-reads them; `killall
Dock`/`Finder` is the usual nudge. Never write a `defaults` key you have not read
first, or the previous value is gone.

## Awake, clipboard, screen

| Need | Command |
|---|---|
| Keep awake 10 min | `caffeinate -u -t 600` |
| Run a command, no sleep meanwhile | `caffeinate -i make test` |
| Copy text | `printf '%s' "$text" \| pbcopy` |
| Read clipboard | `pbpaste` (round-trip verified) |
| Screenshot | `screencapture -x /tmp/shot.png` - **fails here**: "could not create image from display" because the terminal lacks Screen Recording permission |

## Launch agents

```
launchctl list | head -20          # PID  Status  Label ; "-" means not running
launchctl print gui/$(id -u) | head -30
```

To add one, write `~/Library/LaunchAgents/com.johan.job.plist` and
`launchctl bootstrap gui/$(id -u) <plist>`; to remove, `launchctl bootout`. Ask before
installing a background job - it outlives the session.
