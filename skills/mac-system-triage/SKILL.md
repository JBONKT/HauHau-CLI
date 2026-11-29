---
name: mac-system-triage
description: "Maskinhalsa: batteri, swap, termik, disk, portar (pmset, sysctl, df). Use for lagg, varm, batteri, disk full."
triggers: ["batteri", "swap", "termik", "pmset", "varm"]
allowed-tools: ["shell", "read_file"]
---

# mac-system-triage

This is a MacBook Air M1 with **8 GB** unified memory running a 3.2 GB GGUF. Most
"the Mac is slow" reports are memory pressure, not the model. Measure before
advising, and quote the number you saw.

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

- **Swap**: `sysctl -n vm.swapusage` answered `total = 3072.00M used = 1959.25M` with the
  model loaded. Under ~1 GB used is normal; above ~2 GB the box is squeezing and
  every turn gets slower.
- **Battery**: `pmset -g batt` prints e.g. `-InternalBattery-0 (id=…) 54%; discharging; 3:34
  remaining`. That "%" is charge, not health. Health is `MaxCapacity` from `ioreg`
  (100 = 100% of design capacity); `CycleCount` 302 is a lightly used battery.
- **Thermals**: `pmset -g therm` normally answers *"No thermal warning level has been
  recorded"*. That means nothing has throttled yet - it is a pass, not a failure.
- **Disk**: `df -h /` lists `Avail`. 131 Gi available is fine; below ~10 Gi say so
  plainly and offer `du -sh ~/modeller/gguf` (4.2 G here) as the first thing to move.

## Rule

Quote the measured line, then interpret it in one sentence. Do not run ten probes to
answer one question; pick the row above that matches what was asked.
