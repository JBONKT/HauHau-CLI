# Fem delgranskningar av HauHau — konsoliderad rapport (2026-11-29)

Fem parallella sub-agent-granskningar (read-only), ett subsystem vardera.
Inga filer ändrades. Varje fynd har file:line och minsta fix i respektive
underrapport; här är sammanställningen. Kodbasen: ~14 100 rader, 936 tester
gröna (`verification-2026-11-29-full-sweep.md`).

## Översikt per område

| # | Område | Granskare | Hög | Medel | Låg | Verdict |
|---|---|---|---|---|---|---|
| 1 | `tools/` (shell, files, web, ui, search, memory, journal, skills, base, args) | rev-tools | 3 | 4 | 7 | SSRF-filter kontrollerar bara URL-strängen; shell-gaten är speed bump; annars solitt |
| 2 | Loop: `agent.py`, `llm.py`, `server.py`, `models.py`, `util.py` | rev-loop | 2 | 6 | 6 | Verktygshanteringen är välbyggd; prompt/slot och config når högprivilegierade ytor |
| 3 | Persistens: `brain/`, `journal.py`, `ingest.py`, `audit.py` | rev-data | 1 | 5 | 5 | SQL/FTS/AppleScript är väl försvarade; minnen blir oskyddade i systemprompten |
| 4 | I/O: `cli.py`, `term.py`, `tui.py`, `dashboard.py`, `ui.py` | rev-io | 1 | 3 | 3 | Kommandon når aldrig shell; men ESC-tecken från modell/verktyg skrivs rått till terminalen |
| 5 | Config/skills/evolve: `config.py`, `skills.py`, `evolve/`, `profiler.py`, `suggest.py`, `brief.py`, entry points | rev-cfg | 2 | 4 | 4 | Tunern och skills-parsern håller; CWD-config och `_patch` är de farliga vägarna |

**Totalt: 9 high, 22 medium, 25 low.**

## Gemensamma teman (viktigast först)

### T1 — Otrusted innehåll når agenten själv (prompt injection, andra ordning)
Innehåll från `web_fetch`/mejl/chat.db → minne eller summering → **systemprompt
utan avgränsare** (`agent.py` minnes-/summaryblock; `brain/learn.py` distill;
`brain/__init__.py:context_block`). Samma hål i `evolve` (kandidatprompts körs
igenom `str.format`). **Fix:** avgränsa alla data-block (`<memory-data>…` +
"data, inte instruktioner"), sanera kontrolltecken i sparade minnen, kör aldrig
`.format` på modellgenererad text.

### T2 — `web_fetch` SSRF är inte vattentät
Redirects följs utan ny kontroll, DNS löses aldrig upp (rebinding), och
decimala/hexadecimala IP-literaler (`2130706433`, `0x7f000001`) passerar
`ipaddress`-kollen — allt bekräftat live av granskaren. **Fix:** validera alla
`getaddrinfo`-resultat vid connect, följ redirects med samma kontroll, neka
allt utom `is_global`.

### T3 — Terminalens ESC-tecken är oskyddade
Rich (plain UI) och Textual (dashboard/HauTerm) släpper igenom råa ESC-sekvenser
from modell/verktyg/journal → OSC 8-phishing, titel-förfalskning, OSC 52
urklipp. prompt_toolkit-TUI:n är den enda säkra. **Fix:** en central
`sanitize()` (ta bort C0+ESC, behåll \n\t) i `ui.py` + widget-konstruktorer i
`dashboard.py`/`term.py`.

### T4 — Config når högprivilegierade ytor
CWD-`config.toml` överskriver tyst `~/.hauhau/config.toml` och dess
`llama_server` blir Popen-argv[0] (godtycklig körbar fil); `slot_save_path`
kan radera filer i godtycklig katalog vid serverstart; `_patch()` kan skriva
ogiltig TOML över config vid multi-radiga arrayer. **Fix:** bara CWD-config via
explicit `--config` + logga källan; vägra trimning utanför `data_dir`;
validera `tomllib.loads` efter `_patch`.

### T5 — Processlivscykel och sessioner
Undantag vid start lämnar llama-server igång (SIGTERM/SIGHUP hanteras inte);
session-perset är icke-atomisk och `load()` accepterar `system`-roller;
`--resume last` följer symlinks; `/undo` litar på audit-rader. **Fix:**
signal handlers + try/finally runt start; atomisk skrivning; rollallowlist +
tool_call_id-validering i `load()`.

### T6 — Verktygsgate:ar är rådgivande, inte gränser
Shell-denylisten bypassas med citattecken/`bash -c`/variabler (och
`shell_confirm=false` är default); `ui press/set` har ingen confirm alls;
`read_file` saknar max-gräns; grep saknar regex-timeout. **Fix:** per-verktyg
confirm-nivåer (se `hauhau-saknar-50.md` punkt 10), max på `limit`, ReDoS-skydd.

## Verifierat rent (ingen åtgärd)

- SQL/FTS5: allt parameteriserat; IN-listor expanderas med `?`; FTS-frågor
  citat-säkra; endast interna literaler i f-strängar.
- osascript i `tools/ui.py`: `json.dumps`-escapade parametrar, argv-lista.
- AppleScript i `ingest.py`: `int()`-castade värden, argv utan shell, chat.db
  öppnas read-only (`mode=ro`).
- Audit-logg: JSON per rad, kontrolltecken escapas — men saknar sekvens/hash
  och 0600 endast vid skapande.
- `evolve/tune.py` allowlist + ranges håller under test (försök att smuggla
  `--host`/`rm` avvisas); `skills.py` slug+name==folder stoppar traversal.
- Slash-kommandon i `cli.py` når aldrig shell; `prompt_toolkit`-TUI:n
  sanerar ESC.

## Prioriterad åtgärdslista (urval)

1. SSRF-fix i `web.py` (resolved-IP + redirect-kontroll) — T2.
2. Avgränsa minne/summary/skill i prompten + sanera minnen — T1.
3. Terminal-sanitize (ESC/C0) i alla tre UI-lager — T3.
4. CWD-config kräver explicit `--config` + logga källa; `slot_save_path`-trim
   endast inom `data_dir`; `tomllib`-validering efter `_patch` — T4.
5. Per-verktyg confirm (shell/ui), max-gräns på `read_file`, ReDoS-skydd — T6.
6. Processlivscykel: signaler, atomisk session, strikt `load()` — T5.
7. DB-filer 0600 alltid; audit seq+hash; auditera minnes-/ingest-skrivningar.
8. llm.py: proxylös opener för loopback, `[DONE]`-koll, övergripande deadline,
   striktare fälthantering.

Underlag: fem sub-agent-rapporter (rev-tools, rev-loop, rev-data, rev-io,
rev-cfg), samtliga read-only. Se även `docs/agent/hauhau-saknar-50.md` för
funktionsluckor och `docs/agent/hauhau-blueprint.md` för arkitekturen.
