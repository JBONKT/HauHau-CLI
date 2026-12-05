# HauHau — Blueprint

Arkitekturöversikt för HauHau: en konversationsagent som kör helt lokalt —
egen GGUF-modell via `llama.cpp`, inga API-nycklar, inga moln. Diagrammet och
siffrorna speglar koden per 2026-11-29 (~14 100 rader Python, 936 tester,
grönt enligt `docs/verification/verification-2026-11-29-full-sweep.md`).

---

## 1. Designprinciper

1. **Lokalt först**: modellen, minnet, sessionerna och loggarna lever under
   `~/.hauhau` och repot. Ingen nätverkstrafik utom explicit `web_fetch`.
2. **Liten modell, stödjande scaffold**: agenten är byggd för en 2–8B-modell
   på 8 GB — därför gör verktygen det tunga (felmeddelanden som lär,
   parametriserad SQL, kill-tree), aldrig modellen.
3. **Progressive disclosure**: bara namn + beskrivning per skill/resident
   index i prompten; detaljer laddas på begäran via `skill`-verktyget.
4. **Tokensnålhet som funktionskrav**: 8k kontext är en hård budget;
   komprimering, summering och mätning finns inbyggt (se `tokensnal-60`).
5. **Fail-fast + nudge i stället för stelna**: upprepade fel anrop svaras med
   "ändra tillvägagångssätt"; loopen nudgar i stället för att dö.
6. **Mät först**: `/eval`, `/perf`, `/tune` och auditloggen gör beteendet
   synligt innan det ändras.

## 2. Komponentkarta

```mermaid
flowchart TD
    U[Användare] --> UIX{I/O-lager}
    UIX -->|plain / piped| C[cli.py]
    UIX -->|fullskärm| T[tui.py + term.py]
    UIX -->|widgets| D[dashboard.py]
    C --> A[agent.py - loopen]
    A --> L[llm.py - klient]
    L --> S[server.py - llama-server]
    A --> R[Registry - tools/]
    R --> SH[shell.py]
    R --> FI[files.py]
    R --> SE[search.py]
    R --> WE[web.py]
    R --> UT[ui.py - osascript]
    R --> ME[memory.py]
    R --> JO[journal.py]
    R --> SK[skills.py-tool]
    A --> B[brain/ - SQLite + FTS5 + embeddings]
    A --> SKI[skills.py - SKILL.md-discovery]
    A --> J2[journal.py - persistens]
    A --> AU[audit.py]
    C --> EV[evolve/ - suite + tune + prompts]
    C --> CO[config.py - TOML]
    C --> PR[profiler.py]
    C --> SU[suggest.py + brief.py]
```

## 3. Modulkarta

| Modul | Rader | Ansvar |
|---|---|---|
| `cli.py` | 1937 | Kommandon (`/…`), uppsättning av agent, registry, I/O-val |
| `term.py` | 1315 | Terminal abstraction: bredd, färger, pty, piped-detektion |
| `agent.py` | 946 | **Loopen**: request-bygge, tool calls, nudge, repeat-skydd, komprimering, sessioner |
| `tui.py` | 832 | Fullskärmsgränssnitt (Textual), rullning, resize |
| `brain/store.py` | 812 | SQLite + FTS5 + embeddings: minnen, journal, sammanfattningar |
| `dashboard.py` | 805 | Widget-dashboard för prestanda/minne |
| `ui.py` | 661 | Rich-baserad utmatning, statusrader, tokenräknare |
| `config.py` | 528 | TOML-laddning, typtving, sanity-clamps, profiler |
| `evolve/tune.py` | 526 | Begränsad hill-climb på tunables (allowlist + ranges) |
| `ingest.py` | 495 | Mail/Calendar/Reminders (osascript) + chat.db (read-only) |
| `skills.py` | 397 | SKILL.md-parser, discovery, prompt-block (se avd. 7) |
| `llm.py` | 382 | OpenAI-kompatibel klient, streaming, reasoning, usage |
| `journal.py` | 377 | Persistent journal (parameteriserad SQL) |
| `evolve/prompts.py` | 330 | Promptvarianter för självutveckling |
| `tools/files.py` | 312 | read/write/edit/list, `_resolve()`, O_EXCL-snapshot |
| `tools/shell.py` | 311 | `bash -lc`, denylist + normalisering, kill-tree, confirm |
| `brain/learn.py` | 303 | Distillering av sessioner → minnesutkast |
| `evolve/suite.py` | 279 | Evalsvit (verkliga uppgifter) |
| `profiler.py` | 254 | Hårdvaruprofil → rekommenderade serverflaggor |
| `tools/ui.py` | 241 | osascript JavaScript mot accessibility-trädet (dialoger) |
| `server.py` | 235 | llama-server-processens livscykel, portval, flaggor |
| `models.py` | 221 | Dataklasser (Completion, ToolCall, osv.) |
| `suggest.py` | 197 | Förslag på nästa steg |
| `tools/memory.py` | 125 | Minnesverktyg mot brain |
| `tools/web.py` | ny | `web_fetch` med SSRF-skydd + injektionsmärkning |

Övriga: `tools/search.py` (grep/find-walk), `tools/skills.py` (laddar SKILL.md),
`tools/journal.py`, `tools/args.py` (argumenttving), `tools/base.py`
(Tool/ToolResult/Registry), `audit.py`, `brief.py`, `__main__.py`.

## 4. Verktygsregistret

Byggs i `tools/__init__.py:build_registry()` — varje modul exporterar en
`build(cfg, audit, …)`-funktion, Registry vägrar dubblettnamn och skickar
JSON-schema per verktyg till modellen.

| Verktyg | Källa | Skydd |
|---|---|---|
| `shell` | tools/shell.py | denylist + normalisering (speed bump), `shell_confirm`, kill-tree vid timeout |
| `read_file` / `write_file` / `edit_file` / `list_dir` | tools/files.py | `_resolve()` mot workspace, snapshot före mutation |
| grep/find | tools/search.py | walk med gränser |
| `web_fetch` | tools/web.py | SSRF-refusering (loopback/privat/link-local), `<script|style>`-bortrensning, max-bytes, "innehåll-är-data"-prefix |
| `ui` (read/press/value) | tools/ui.py | accessibility-trädet via osascript, JSON-escapade parametrar |
| memory (remember/forget/recall) | tools/memory.py | endast om brain aktiverad |
| journal | tools/journal.py | endast om journal.enabled |
| skills (ladda SKILL.md) | tools/skills.py | lokala, betrodda filer |

## 5. Agentloopen (`agent.py`)

Tur → `_request()` (systemprompt + skills-block + minnesblock + historik) →
modellen svarar med text och/eller tool calls → `_execute()` kör varje call
(med `_repeat_result()`-skydd: samma call + argument i samma tur vägras med
"ändra tillvägagångssätt") → resultat tillbaka → tills klart eller tak.

- **Nudge**: tom/ambigu answer nudgas (max 2/tur) i stället för att turen dör.
- **Komprimering**: historik summeras vid tröskel; `agent.py` räknar även
  tokenestimat per promptslot.
- **Sessioner**: hela transkriptet persistas och kan återupptas (`--resume`).
- **Avbrott**: Ctrl-C svarar pågående calls i transkriptet så historiken aldrig
  blir ogiltig, och låter barnprocessen (llama-server) leva.

## 6. Brain och inlärning

`brain/store.py` (SQLite, FTS5 för text, embeddings för likhet) →
`brain/learn.py` destillerar efter sessionen minnesutkast (`Draft`) som kan
behållas/merge:as/`/prune`:as → `brain/embed.py` vektoriserar. Agenten får
ett kontextblock som **cachas** tills antalet minnen ändras eller tredje
turen passerat (`_memory_context`) — medvetet för prefix-cache-träffar.

## 7. Skills

Öppna Agent Skills-standardens (agentskills.io): `SKILL.md` med YAML-frontmatter
(`name` = mappnamn, `description` ≤ 180 tecken, valfri `allowed-tools`).
Discovery-ordning: config-skilda dirs → `~/.hauhau/skills` →
`hauhau/builtin_skills/`. Resident prompt innehåller en rad per skill
(≤ 110 tecken); kroppen laddas bara via `skill`-verktyget. Inbyggda idag:
`app-actions`, `dialog-handler`, `security-review`, `self-review`.

## 8. Självutveckling (`evolve/`)

- `suite.py`: evalsvit med verkliga uppgifter och förväntade resultat.
- `tune.py`: hill-climb över **tillåtna** tunables (allowlist + ranges) —
  antar bara värden som slår baslinjen; loggas till `~/.hauhau/evolve/`.
- `prompts.py`: promptvarianter för gated promptevolution.
- Såktestning är medvetet ej byggd (README).

## 9. I/O-lager och konfiguration

Tre gränssnitt mot samma agent: **plain/piped** (svar-enbart på stdout),
**fullskärm** (tui + term), **dashboard**. `profiler.py` gissar flaggor från
hårdvaran; `suggest.py`/`brief.py` ger framskrivna nästa steg och sessionssamman-
fattningar.

`config.toml`-sektioner: `[model]` (gguf, llama_server, n_ctx=8192,
n_threads=4, n_gpu_layers, extra_args), `[generation]` (max_tokens, think,
temperature …), `[agent]`, `[tools]` (t.ex. `web`, `shell_confirm`),
`[brain]`, `[journal]`, `[skills]` (dirs), `[logging]`.

## 10. Säkerhetsmodell

- **Config ägs av användaren** → subprocess argv (server.py) och verktyg.
- **shell**: denylist + normalisering är en speed bump (dokumenterad);
  riktig begränsning = konfirmation + framtida Seatbelt (se saknar-50 punkt 11).
- **web_fetch**: SSRF-refusering + sidtext markeras som data, aldrig
  instruktioner — billigaste injektionsmitigeringen som överlever små modeller.
- **files**: arbetsyterelativa; ingen containment som standard (design).
- **journal/audit**: parametriserad SQL; auditloggen (`/audit`) spårar tool-
  användning, upprepningar och fel.

## 11. Utbyggnadspunkter

- **Nytt verktyg**: modul i `tools/` med `build(cfg, audit, …)` + rad i
  `build_registry()` — schemat är den enda kontraktsytan.
- **Ny skill**: mapp under `builtin_skills/` eller `~/.hauhau/skills`
  (användaren vinner över inbyggd vid namnkrock).
- **Nytt kommando**: `cmd_`-hanterare i `cli.py`, registreras i `/help`-listan.
- **Nästa stora steg** (prioriterat): per-verktyg-konfirmation, Seatbelt,
  tokenbudget per slot, regressionseval i CI, sub-agenter, MCP-klient —
  fullständig ordning i `docs/agent/hauhau-saknar-50.md`.

## 12. Kända avvägningar (dokumenterade, inte buggar)

- `shell_confirm = false` som default (hastighet; ägars k val).
- Ingen fils-containment utöver workspace-relativ `_resolve()`.
- 88-kolumners radbrytning i koden trots `line-length = 120` i ruff —
  kosmetisk drift; `ruff check` är ren och är den enda gaten.
- Evolve antar bara förbättringar med statistisk marginal — ingen
  kontinuerlig självomskrivning.
