# Verification — config restore and live server (2026-12-05)

Machine: Apple M1 Air, 8 GB unified memory, Metal, Homebrew `llama-server`.
Model: `Gemma-4-E2B-Uncensored-HauhauCS-Aggressive-Q4_K_P.gguf` (~3.2 GB) on Desktop.
Branch: `cursor/ralph-review-loop`. Repo config: `config.toml` (data dir `~/.hauhau`).

## Incident

Uncommitted local edits to `config.toml` drifted away from the shipped M1 8 GB
profile:

| Key | Broken local value | Restored (committed) value |
|---|---|---|
| `model.n_ctx` | `48192` | `8192` |
| `model.cache_type_k` / `v` | `q8_0` | `f16` |
| `generation.temperature` | `0.5` | `0.3` |
| `agent.context_budget_tokens` | `3000` | `2000` |

`n_ctx = 48192` is not viable on 8 GB with a 3.2 GB GGUF (KV alone is multi‑GB
at f16). q8 KV remains **not** adopted here: earlier `/tune` trials roughly
halved generation speed. Comments in `config.toml` already warn that q8 needs
an explicit A/B with `/perf` + `/eval` before enablement.

At the time of the fix, nothing answered on `http://127.0.0.1:8080/health`
(HTTP 000 / connection failure). A prior Metal interrupt left a hard abort in
`~/.hauhau/logs/server.log` (`GGML_ASSERT` during cleanup after a second Ctrl‑C).

## Resolution

1. Discarded the dirty tree: `git checkout -- config.toml` so the file matches
   HEAD (`n_ctx=8192`, f16 KV, temp 0.3, budget 2000).
2. Spawned `llama-server` with `ServerManager._spawn_args()` from that config
   (`-c 8192 -ngl 99 -t 4 -np 1 -fa on`, slot path under `~/.hauhau/slots`).
3. Confirmed health and a short chat completion against the live process.

No further value changes were required in `config.toml` beyond restoring the
committed profile and documenting the guardrails (see comments near `n_ctx` and
the README final-configuration section).

## Checks run (2026-12-05)

| Check | Result |
|---|---|
| `GET /health` after restart | **200** `{"status":"ok"}` |
| Spawn argv includes `-c 8192` | yes |
| `POST /v1/chat/completions` prompt `Reply with exactly: hauhau-ok` | **200**, assistant `hauhau-ok` |
| Completion timing | ~20.5 tok/s predicted (cold-ish path; 24 prompt + 6 completion tokens) |
| Health still OK after inference | **200** |

Sample completion (truncated):

```json
{
  "choices": [{"message": {"role": "assistant", "content": "hauhau-ok"}, "finish_reason": "stop"}],
  "usage": {"prompt_tokens": 24, "completion_tokens": 6, "total_tokens": 30}
}
```

## Operator notes

- After editing `n_ctx`, `extra_args`, or KV cache types, restart the backend so
  a leftover process does not keep old flags:

  ```bash
  pkill -x llama-server
  # then either let hauhau manage it, or start with the repo config
  hauhau --config /path/to/HauHau-CLI/config.toml --plain "Reply with exactly: hauhau-ok"
  ```

- Prefer `git checkout -- config.toml` (or discard the hunk) over hand-editing
  when a local experiment leaves the machine unusable; the M1 profile is the
  baseline, not a suggestion.
- Do not treat `ensure()` reusing a healthy foreign server as a successful
  apply of new settings — `restart()` refuses that case on purpose (see
  `hauhau/server.py`).

## Related

- [Final configuration (M1 Air, 8 GB)](../../README.md#final-configuration-m1-air-8-gb)
- [Verification — M1 Air 8 GB after `/tune` (2026-11-27)](verification-2026-11-27-m1-tune.md)
