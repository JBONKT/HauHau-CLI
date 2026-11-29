# Vad jag vet om HauHau — minnesdump 2026-11-29

Allt nedan är mätt eller läst i repot, inte antaganden. Siffror som ändras
(tester, minnen, storlekar) är daterade. Uppdatera hellre än att lita blint på
en gammal rad.

## Maskinen

MacBook Air M1, 8 GB RAM, macOS 27.2.1, 130 GB ledigt av 228 GB. Det är hela
förklaringen till nästan varje designval i projektet: en 3,2 GB modell + KV-cache
får inte plats två gånger, så allt handlar om att inte slösa minne.

## Projektet

- Sökväg: `/Users/johan/HauHau-CLI` (inte `$HOME` — står i systemprompten, för
  agenten gissar annars).
- Git: branch `feature/version-command`, HEAD `215f78d` ("skills: keep the
  routing cue when a description is clipped"). Inget committat sedan dess;
  ~30 ändrade filer + untracked `hauhau/policy.py`, `hauhau/tools/web.py`,
  `skills/`, `docs/agent|bil|verification/` ligger och väntar.
- Storlek: ~25 000 rader Python totalt, varav ~14 100 i paketet
  (`hauhau/` + `tools/` + `brain/` + `evolve/`). Repo utan `.venv` ≈ 4 MB.
- Layout: ett paket, en fil per ansvar (`agent.py` loop, `cli.py` Runtime +
  slash-kommandon, `ui.py`/`tui.py`/`term.py` tre renderingar, `dashboard.py`
  webbsidan, `server.py` llama-server-livscykel, `llm.py` HTTP/SSE, `skills.py`,
  `policy.py`, `brain/` minne, `evolve/` tune+suite, `tools/` nio verktyg).

## Data i `~/.hauhau`

| Del | Storlek | Innehåll |
| --- | --- | --- |
| `logs/` | 3,5 MB | `audit.jsonl` (varje händelse), `server.log` (llama-server) |
| `sessions/` | 464 KB | sparade konversationer |
| `brain/` | 256 KB | `brain.db`, 210 minnen, FTS5-index |
| `journal/` | 128 KB | `journal.db`, 50 poster (mejl, kalender, meddelanden, samtal) |
| `evolve/` | 36 KB | tune-historik och eval-resultat |
| `history/` | 16 KB | kommandohistorik |
| `slots/` | 0 B | KV-cache på disk — tom tills en slot sparas |

Audit-fördelning över de senaste 500 händelserna: `suggest.propose` 258 (störst
— förslagen är billiga men skrivs mycket), `tool` 76, `learn` 30, `skill_load`
16, `shell` 16, `server.start` 15, `eval` 15, `rag_query` 14, `tune.trial` 12,
`nudge` 7.

## Modellen och KV-mattematiken

Aktiv modell: `Gemma-4-E2B-Uncensored-HauhauCS-Aggressive-Q4_K_P.gguf`,
3,45 GB, i `/Users/johan/modeller/gguf/`. Reserv: `LFM3-1.7B-Q4_K_M.gguf`,
1,10 GB. GGUF-metadata (läst ur filen): 35 lager, `head_count_kv = 1`,
`key_length = value_length = 512`, `context_length = 131072`, embedding 1536.

Det ger **70 KB/token KV-cache i f16** och 37 KB/token i q8_0:

| n_ctx | KV f16 | KV q8_0 |
| --- | --- | --- |
| 8 192 | 560 MB | 296 MB |
| 12 288 | 840 MB | 444 MB |
| 16 384 | 1 120 MB | 592 MB |
| 24 576 | 1 680 MB | 892 MB |

`ps -o rss` ljuger om servern (vikterna är mmap:ade). Det ärliga måttet är
`footprint -p <pid>`: **5 176 MB** för en server med `-c 12288`. En andra
server på port 8081 (24 576, q8_0) laddade men **dödades av minnestryck** — två
servrar får inte plats, så A/B genom att köra två samtidigt är inte en väg.

## Varför fönstret är 16 384 nu

Räkningen som styr allt: `context_budget_tokens + fast kostnad + svar ≤ n_ctx`.
Fast kostnad per anrop är ~2 800 tokens (systemprompt med skill-index ~1,2k +
verktygsscheman ~1,55k). Med 3 000-tokens svar blir det 10 000 + 2 800 + 3 000 =
15 800 ≤ 16 384.

Tidigare: 12 288 fönster med 6 000 budget. 12k+3,2 GB vikter trivdes inte; 8k var
för litet för ett fullt svar. Disk-cachen gör resten: `--slot-save-path` låter en
ny session läsa tillbaka slotten i stället för att räkna om prefill (~4–8 s), och
kostar bara SSD. `slot_keep = 4` filer, nyaste vinner.

q8_0-KV halverar cachen och hade gett 24 576 tokens för samma minne, men en
mätning på den här maskinen (före `-fa on`) visade ~halverad genereringshastighet.
Därför är `cache_type_k/v = "f16"` default tills det A/B-testats.

Två skydd mot att ljuga om fönstret: `clamp_context_budget()` sänker budgeten mot
serverns **faktiska** `/props` med en varning i stället för att svara 400 mitt i
en konversation, och `ServerManager.observe()` gör att `/status` visar den
körande serverns fönster, inte konfigurationens.

## Verktygsytan

Nio alltid närvarande: `read_file`, `write_file`, `edit_file`, `list_dir`,
`find`, `grep`, `shell`, `ui`, `web_fetch`. Därutöver `memory_*` och
`journal_*` när brain/journal är på, och `skill` när skills är på.

`web_fetch` (ny denna session) har SSRF-skydd (loopback nekas om inte
`tools.allow_loopback`), 400 KB tak, HTML→text, och resultatet prefixas som
otrustad data. `shell` går genom `policy.py`: `irreversible_reason()` delar upp
kommandot per segment, struntar i text inom citattecken, och nekar `git push`,
`rm -rf`, `sudo` med mera även i auto-läge när det inte finns någon
bekräftelsedialog. Det finns ingen `web_search`, ingen MCP-klient, inga
sub-agenter, inget git-verktyg.

## Skills

29 st (25 i repot `skills/` + 4 inbyggda: `app-actions`, `dialog-handler`,
`security-review`, `self-review`). Ordning: `skills.dirs` → `workspace/skills` →
`<data_dir>/skills` → builtins, först vinner — en kopia i `~/.hauhau/skills`
överskuggar en inbyggd.

Bara namn + en rad beskrivning ligger i prompten; kroppen laddas med `skill`-
verktyget. Tak: `MAX_LISTED = 40`, `INDEX_LINE_CHARS = 80`,
`DESCRIPTION_CHARS = 180`. En router (`router = "hint"`) väljer skill på
`triggers:`-fraser innan modellen ser indexet; "off" låter modellen välja själv,
"load" injicerar hela proceduren.

## Minnet

Tre separata lager, medvetet olika:

- **Brain** (`brain/store.py`, `brain.db`): beständiga fakta, 210 st, FTS5 med
  synonymer och prefixmatchning, halveringstid 30 dagar, dedupe på jaccard 0,9 /
  containment 0,8, injicerar max 2 000 tecken per anrop (5 träffar).
- **Journal** (`journal.py`, `journal.db`): vad som *hände* — mejl, kalender,
  meddelanden, samtal. Decayar aldrig. Läser iMessage/samtal kräver Full Disk
  Access för Python-tolken; Mail/Kalender/Påminnelser kräver Automation.
- **Sessions/history**: konversationer och kommandon, för `/show`, `/undo`,
  `/compact`.

## Kvalitetsgrindar

- 936 tester (`unittest discover`), alla gröna; ruff rent på `hauhau tests scripts`.
- `scripts/screen_ui_check.py`: 10/10 riktiga pty-checkar av fullskärmsramen.
- `scripts/tui_check.py`: 18/18 av `--tui`-dashboarden.
- `/eval`: 23 uppgifter, varav 6 kräver rätt skill (routern). Rapporterar pass^k
  och tokens per klarat uppgift.
- Smoke-test: `python -m hauhau --config /tmp/hauhau-live/config.toml
  --data-dir /tmp/hauhau-live/data --no-brain "say ok in one word"`.

## Kommandon du faktiskt använder

Starta: `cd /Users/johan/HauHau-CLI && .venv/bin/python -m hauhau` (fullskärm),
`--tui` för dashboarden, `--no-brain` för en ren körning.

Slash-kommandon idag: `/audit /brief /clear /compact /config /context /eval
/evolve /exit /forget /help /journal /learn /mem /model /perf /private /prompt
/prune /quit /remember /save /show /skills /status /sync /tools /tune /undo
/version`.

Nudge (extern pådrivning): `scripts/nudge.py --idle-seconds 180`, med egen
min-gap och timtak.

## Säkerhetsmodell och arbetsregler runt projektet

- `shell_confirm = false` (auto), men denylistan och `policy.py` är kvar som
  gupp — inte som garanti. Ingen sandbox (`sandbox-exec`) finns.
- Ingen hemlighets-redaktion i journal/brain/sessions: nycklar kan hamna i
  klartext där.
- Därför: jag committar aldrig utan att du säger det, stage:ar aldrig, revertar
  aldrig dina ändringar, och dödar/startar aldrig om din app eller din
  llama-server. Dashboarden kan ligga på ttys000.

## Kända brister, i den ordning de är värda att åtgärda

1. `web_search` saknas — agenten kan hämta en URL men inte hitta en.
2. MCP-klient saknas — inga MCP-servrar kan användas.
3. En global `max_tokens` (3 000) för allt: en lookup slösar, en kodfil klipps.
4. Inget TTL på gamla verktygsresultat: filinnehåll från tur 3 ligger kvar i tur 20.
5. Inga parallella verktygsanrop (allt sekventiellt), ingen diff-preview före
   `edit_file`, ingen `/trace`.
6. `hauhau/llm.py:163` har `max_tokens` 1024 som fallback medan config säger
   3 000 — en anropare som glömmer parametern får tysta korta svar.
7. `_slot_path` (hauhau/server.py) rensar de fyra nyaste cacharna oavsett modell;
   efter modellbyte kan rätt cache slängas. Per-modell-mapp vore rätt.

## Öppna trådar

- q8_0-KV ska A/B-testas med `/perf` + `/eval` innan det slås på.
- `n_gpu_layers = -8` valdes av `/tune` (26,3 mot 25,0 tok/s mot full offload);
  profilern föredrar fortfarande 99 — värt att köra om `/tune`.
- Fönstret 16 384 kräver att appen startas om innan det gäller; en gammal server
  på 12 288 klampas automatiskt ned.
