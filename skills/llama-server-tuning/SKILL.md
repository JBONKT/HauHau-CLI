---
name: llama-server-tuning
description: "llama-server on this 16 GB Mac: flags, /health, /props, tok/s. Use for snabbare, n_ctx, ngl, startar inte."
triggers: ["llama-server", "ngl", "tok/s", "n_ctx", "flash"]
allowed-tools: ["shell", "read_file", "grep"]
---

# llama-server-tuning

Binary: `/opt/homebrew/bin/llama-server` · model dir `~/modeller/gguf` (4.2 G total).
Current model: `Gemma-4-E2B-Uncensored-HauhauCS-Aggressive-Q4_K_P.gguf` (3.2 GB),
`n_ctx 32768`, `n_threads 4`, `n_gpu_layers -8` on this 16 GB Mac. KV is about 70 KB/token, so 32k is about 2.3 GB.
A one-word check on 2026-12-01 did about 29 tok/s.

## Flags that matter here

| Flag | Meaning on this box |
|---|---|
| `-m <gguf>` | weights; 3.2 GB on this 16 GB Mac |
| `-c 16384` | context in config.toml. KV cache grows with it. Measure before raising it |
| `-ngl -8` | offload all but the last 8 layers. Kept because it was faster than full offload on the previous 8 GB profile; re-measure with `/perf` before changing it |
| `-t 4` | threads in config.toml. Measure before raising it |
| `-fa on` | flash attention, faster prompt processing on Metal |
| `-np 1` | one slot; auto parallel is 4 slots and multiplies the KV cache |
| `-lm none` | stream weights from SSD instead of memory-mapping (RAM pressure) |
| `-ctk q8_0` | **do not**: measured roughly half generation speed on this machine |

## Observing a running server

```
curl -s -m 3 http://127.0.0.1:8080/health            # {"status":"ok"}
curl -s -m 3 http://127.0.0.1:8080/props | jq '.default_generation_settings.params | {temperature, top_p, n_ctx}'
grep 'prompt eval time' ~/.hauhau/logs/server.log | tail -3
```

`server.log` prints, per request, `prompt eval time = … ms / N tokens ( x ms per token, Y
tokens per second)` and `eval time = …` (generation). Use those two numbers, not a
feeling: prefill speed is the `prompt eval` rate, generation speed is the `eval` rate.

## Benchmarking properly

1. One throwaway request first (warmup) - otherwise the first number includes load.
2. Two reps, take the median, same prompt both times.
3. Change **one** key, restart, measure, compare; write the result down (the tuner does
   exactly this and records `tune.trial` / `tune.adopt` in `audit.jsonl`).

`/tune` in HauHau automates it; `/tune model.n_gpu_layers` limits the search to one key.

## When it will not start

- `llama-server exited with code N` → read `~/.hauhau/logs/server.log`, the last lines
  name the rejected flag or the unreadable GGUF.
- Port already in use → `lsof -nP -iTCP:8080 -sTCP:LISTEN`. A server Hauhau did not
  start is reused untouched and cannot be restarted from inside.
- "model file not found" → check `[model] gguf` is absolute and exists.
- Startup timeout is `[model] startup_timeout` (120 s here); a 3.2 GB file on a cold
  page cache can take most of it.
