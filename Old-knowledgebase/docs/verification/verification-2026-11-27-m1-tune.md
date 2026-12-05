# Verification — M1 Air 8 GB after `/tune` (2026-11-27)

Machine: Apple M1, 8 GB unified memory, Metal, `llama-server` 1.1.0 (Homebrew).
Model: `Gemma-4-E2B-Uncensored-HauhauCS-Aggressive-Q4_K_P.gguf` (~3.2 GB).
Config: repo `config.toml` (data dir still `~/.hauhau`).

## Tuned settings

| Key | Value | Notes |
|---|---|---|
| `model.n_ctx` | `8192` | unchanged |
| `model.n_threads` | `4` | unchanged (7/8 not faster) |
| `model.n_gpu_layers` | **`-8`** | adopted by `/tune` (~26.3 vs ~25.0 tok/s baseline at 99) |
| `model.extra_args` | `["-lm", "none", "-fa", "on", "-np", "1"]` | unchanged; `--cache-reuse` refused by server |
| `brain.top_k` | `5` | 3/8/12 not adopted |

Trial log (local, not in git): `~/.hauhau/evolve/tuning.jsonl`.

Profiler still recommends `n_gpu_layers = 99` for Apple Silicon full offload. The adopt is a small gen bump in the usual ~26 tok/s noise band; re-run `/tune` or set `99` to revert.

## Unit suite

```text
TERM=dumb .venv/bin/python -m unittest discover -s tests -q
Ran 813 tests in 16.801s
OK
```

(`TERM=dumb` keeps `cli.main` tests on the plain UI; a real TTY can hang Textual alternate-screen paths.)

## Live end-to-end (tuned config)

| Check | Result |
|---|---|
| `hauhau --version` / `-V` / `/version` | `hauhau 0.1.0` |
| One-shot prose | `e2e-ok` · ~22 tok/s |
| One-shot shell | `echo` + `uname` → Darwin · ~23 tok/s |
| Multi-turn recall | codeword round-trip OK |
| Interactive shell (`df -h /`) | OK |
| `/perf` | ~27.1 gen tok/s · ~224 prompt tok/s · ~0.17s latency |
| `/eval` | **13/14 (93%)** — fail: `python-version` called `find` |
| Clean `/quit` | distill + bye; managed server stopped |

## Conclusion

Unit suite green; live stack stable under `n_gpu_layers = -8` with gen speed and `/eval` in the same band as the prior full-Metal 8 GB profile.
