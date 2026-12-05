---
name: mac-system-triage
description: "Maskinhalsa: batteri, swap, termik, disk, portar (pmset, sysctl, df). Use for lagg, varm, batteri, disk full."
triggers: ["batteri", "swap", "termik", "pmset", "varm"]
allowed-tools: ["shell", "read_file"]
---

# mac-system-triage

This is Johan's Mac with **16 GB** unified memory running a 3.2 GB GGUF. Most
"the Mac is slow" reports are memory pressure, not the model. Measure before
advising, and quote the number you saw. Do not reuse numbers from an older machine.

## One command per question

| Question | Command |
|---|---|
| macOS version / build | `sw_vers` |
| Chip, cores, RAM | `sysctl -n machdep.cpu.brand_string` · `sysctl -n hw.ncpu` · `sysctl -n hw.memsize \| awk '{print $1/1073741824" GB"}'` |
| Free disk | `df -h / \| tail -1` |
| Volume detail (APFS, free bytes) | `diskutil info / \| grep -E 'Volume Name\|File System\|Free Space'` |
| Swap in use | `sysctl -n vm.swapusage` |
| Memory pressure (page stats) | `vm_stat \| head -8` |
| Battery state | `pmset -g batt` |
| Battery health | `ioreg -rn AppleSmartBattery \| grep -E '"CycleCount"\|"MaxCapacity"'` |
| Thermal throttling recorded | `pmset -g therm` |
| Top CPU processes | `ps -Ao pid,pcpu,rss,comm -r \| head -8` |
| What listens on a port | `lsof -nP -iTCP:8080 -sTCP:LISTEN` |
| All listening ports | `lsof -nP -iTCP -sTCP:LISTEN \| head -12` |
| WiFi network | `networksetup -getairportnetwork en0` |

## Reading the numbers on this machine

- **Swap**: read `sysctl -n vm.swapusage` now. Above about 2 GB used, the machine is squeezing and turns get slower.
- **Battery**: a desktop may have none. `pmset -g batt` "%" is charge, not health. Health is `MaxCapacity` from `ioreg`.
- **Thermals**: `pmset -g therm` normally answers *"No thermal warning level has been
  recorded"*. That means nothing has throttled yet - it is a pass, not a failure.
- **Disk**: `df -h /` lists `Avail`. 131 Gi available is fine; below ~10 Gi say so
  plainly and offer `du -sh ~/modeller/gguf` (4.2 G here) as the first thing to move.

## Rule

Quote the measured line, then interpret it in one sentence. Do not run ten probes to
answer one question; pick the row above that matches what was asked.
