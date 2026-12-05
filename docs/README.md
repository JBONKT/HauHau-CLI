# Docs

Design notes, research and reviews for HauHau. Nothing here is loaded at
runtime — the agent reads `README.md`, `config.toml` and `skills/`. These files
are for whoever maintains the package.

## agent/

How HauHau is built and what it still lacks.

| File | What it is |
| --- | --- |
| `agent-byggande-110-punkter.md` | 110 building blocks for an agent, checked against this one |
| `hauhau-saknar-50.md` | 50 concrete gaps, ranked |
| `tokensnal-60-punkter.md` | 60 token-economy ideas and which are implemented |
| `pycharm-tutorials-index.md` | Index of the PyCharm material and what transfers here |
| `db-analysis-2026-11-29.md` | When the SQLite store should move to something else |
| `hauhau-minne-2026-11-29.md` | Everything measured about this package in one place: machine, model, KV arithmetic, data dir, tool surface, skills, memory layers, gates, known gaps |
| `hauhau-web-design.md` | Designförslag: Hauhau Web — same agent in the browser; layout, insight panels, design system, SSE, security (127.0.0.1 only) |

## bil/

Car research for the track car (2018 Caddy 2.0 TDI DFSF, amateur class):
diagnostics, CAN, ECU work and what may legally and safely be changed for
track use. Start at `bil/index.md`.

## verification/

Dated records of measured claims (tuning runs, before/after numbers). A claim
in `README.md` that depends on a measurement points here.
