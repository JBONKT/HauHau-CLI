# Granskning och prestandatest — 2026-11-29

Andre genomgång av grenen `feature/version-command`. Fyra oberoende granskare
(läs-och-mät-uppdrag, inga ändringar i trädet) plus en egen prestandaharness.
Allt nedan är mätt på den här maskinen: M1 Air, 8 GB, Gemma-4-E2B Q4_K_P,
llama-server med `-c 16384 -ngl -8 -t 4 -fa on -np 1`.

## Slutläge

| Kontroll | Resultat |
| --- | --- |
| `unittest discover -s tests` | **1014 tester OK** på 26,8 s (var 945 på 63,5 s), inga varningar |
| `ruff check .` | rent |
| `compileall hauhau` | OK |
| `scripts/bench.py` | 29/29 mätningar inom budget |
| E2E mot modellen | verktygskörning, svar, inga orphan-processer |

## Prestanda före/efter

| Mätning | Före | Efter | Orsak |
| --- | --- | --- | --- |
| `hauhau --version` | 196 ms | **30 ms** (`--profile` kvar: ~0,3 s) | `__main__` svarar innan TUI-stacken importeras |
| Bygge av verktygsregistret | 5,64 ms | **0,02 ms** | `build_opener()` laddade CA-bunten från disk vid varje bygge → lat, cachad opener |
| `list_dir`, 1000 poster | 11,9 ms (25,4 kall) | **4,0 ms** | en `os.scandir` i stället för tre `stat` per post (3001 → 1 syscall i testet) |
| `PtyShell.close()` | 2212 ms | **48 ms** | pty:n dränerades aldrig, så skalet blockerades och dödades efter tidsgränsen |
| `PtyShell.start()` | 435 ms | **124 ms** | `_drain_startup` sov alltid 0,4 s i onödan |
| Hela testsviten | 63,5 s | **26,8 s** (1014 tester) | pty-fixen (~24 s), att TUI-testerna skriver hela raden i stället för per tecken, och att stopp-nåden går att korta i tester |
| `test_term` | 42,9 s | **7,8 s** | tangentbufferten, plus att de tre tidsgränstesterna inte längre väntar ut 1,5 s nåd |
| `brain.stats()` i toolbaren, 5000 minnen | 0,37 ms per rendering | **0,37 ms per 2 s** | siffran delas av header, panel och toolbar och förnyas på timer |
| `hauhau --version` mot interpretergolvet | 30 ms | **26,8 ms** (`python -c pass`: 22,9 ms) | flaggan är nu 3,9 ms från att vara en tom tolk |
| Uppstartens hårdvaruprobe | 62 ms | **7 ms** | `probe()` startar bara `llama-server --version` för `--profile` och första auto-tune |
| `skills.route()`, 300 skills | 31,6 ms | **0,29 ms** | ägarskapet för varje trigger räknas en gång, inte per skill |
| `_shrink_tool_results`, 400 meddelanden | 28 ms | **3 ms** | totalen räknas en gång och justeras per klipp |
| `grep` med `(a+)+$` | hängde (>120 s) | **vägras direkt** | statisk avvisning av nästlade kvantifierare |
| Audit-kedjan, 4 trådar | 91/600 rader obevisbara | **0/600** | `seq` + hash + append i samma kritiska sektion |
| Nudge mitt i en tur | full om-prefill | **inget** | nudgen är ett sista användarmeddelande i stället för ett systemblock |
| Sista steget i en tur | tappade `tools` | **behåller** | instruktionen ligger i svansen, prefixet är oförändrat |

Mikrovägar som redan var bra och förblev bra: `sanitize` 0,01 ms/KB,
`read_file` 1,2 MB 0,57 ms, `write_file` 1 MB 1,13 ms, `brain.search` 1,3 ms
(1 k rader) / 4,7 ms (6 k), `journal.search` 0,74 ms, `audit.log` 0,08 ms,
session persist/load ~1 ms, SSE-parse 3,5 ms per 2000 chunks, peak RSS 57 MB.

## Vad modellen kostar (riktig backend)

| Situation | Tid |
| --- | --- |
| Kall one-shot (hanterad server) | 10,6 s: modelladdning 7,8 s + första prefill 1,5 s + stop 0,6 s |
| Varm tur, trivial fråga | 0,5–0,8 s |
| Prefill, kall | 824–863 tok/s |
| TTFT med träffad prefixcache | 150–190 ms |
| Generering | 19–25 tok/s |

Prefixcachen gör att prompternas längd nästan inte kostar något: vid 1904
prompt-token var TTFT fortfarande 158 ms eftersom bara deltat prefillades.
Det som kostar är (a) att röra promptens huvud, (b) dekodning, (c) ett extra
steg. Verktygsschemana är 874 token (mätt delta med/utan `tools`) ≈ 1,0 s kall
prefill — den enskilt största fasta kostnaden. Med repots egen config och 29
skills är hela prompten 2809 token (scheman 1406, skills 614, historik 336,
autonomi 211, personlighet 191).

## Fynd som åtgärdats

Allvarlighetsgrad enligt granskarnas rapporter.

**HIGH**

1. **DNS-rebinding kringgick SSRF-skyddet** (`tools/web.py`). Namnet slogs upp
   två gånger: kontrollen såg en publik adress, `http.client` kopplade upp mot
   loopback. Nu slås namnet upp en gång, adressen fästs och en egen
   anslutningsklass dialar den; SNI/värdverifiering är oförändrad. Regressionstest
   matar en resolver som svarar olika per anrop och kräver att looppback-servern
   aldrig nås.
2. **`load()` avvisade sessioner agenten själv skrivit** (`agent.py`). Fallback-id
   `call_0` återanvänds varje tur, så global unikhet slog ut varje session med
   verktygsanrop — och nästa avslut skrev den tomma sessionen över den. Parkontroll
   är nu lokal per assistentmeddelande; fem injektionsformer avvisas fortfarande.
3. **`_tune()` före migreringen i samma `try`** (`brain/store.py`). En tillfällig
   låsning hoppade över `_add_columns()`, och varje skrivning föll på
   `no such column: norm_hash` resten av sessionen. Nu `_prepare()` med
   migrering först och nytt försök på skrivvägen: lagret läker när låset släpper.
4. **Audit-kedjan byggdes utanför låset** (`audit.py`). 91 av 600 rader gick inte
   att verifiera med fyra trådar. `seq`, hash och append är nu en kritisk sektion.
5. **`PtyShell.close()` dränerade aldrig pty:n** (`term.py`). Skalet blockerades
   på sin egen exit-ekko, så varje stängning tog hela 2 s och dödade ett friskt
   skal. 2212 ms → 48 ms, och 24 s försvann ur testsviten.
6. **Nudgen låg i systemprompten** (`agent.py`), dvs. i promptens huvud, och
   ogiltigförklarade prefixcachen för hela transkriptet — för en rad som lever en
   enda request. Nu ett sista användarmeddelande.

**MEDIUM**

7. `<memory-data>` kunde stängas av minnets egen text: `<`, `>` och
   U+2028/2029/0085 escapas nu vid rendering (rader skrivna före fixen ligger
   kvar i databasen).
8. `ui press/set` var fail-open: vakten kördes bara om `confirm` fanns, och i
   standardkonfigurationen (`shell_confirm = false`) finns den inte. Frågar nu
   alltid, och vägrar när det inte finns någon att fråga — som `shell`/`files`.
9. Listan över oåterkalleliga kommandon missade `rm --recursive --force`,
   `git -C <dir> push`, `git -c … push` och `find … -delete`.
10. `grep`s ReDoS-skydd kunde inte avbryta en enda `re.search()` (och `re` håller
    GIL:en, så en vakt-tråd hjälper inte — mätt). Nästlade kvantifierare vägras
    före kompilering, rader matchas upp till 4000 tecken, tidsgränsen kontrolleras
    löpande, `tools.grep_timeout` är ett riktigt configfält och avbrutna sökningar
    märks `[incomplete: …]`.
11. Audit/journal/brain skapades 0644 och chmod:ades efteråt. Nu 0600 vid skapande
    och katalogen 0700.
12. `model.llama_server` och `extra_args` gick rakt in i `Popen` medan configfilen
    låg i modellens skrivområde. `_sanity` kräver en riktig binär, kastar argument
    som pekar in i datakatalogen, och `write_file`/`edit_file` vägrar skriva
    agentens egen config eller sitt state.
13. Journalens rollback tog bara `sqlite3.Error`; `TypeError` från `json.dumps`
    lämnade en halv batch som nästa `set_state()` committade.
14. Streamens tidsgräns var ett totaltak: en långsam men frisk ström dödades mitt i
    svaret. Nu idle-semantik som förnyas per event.
15. `persist()` använde en delad `<namn>.json.tmp`; två skrivare stal varandras
    tempfil. Nu unik tempfil + `os.replace`.
16. `hauhau --version` importerade hela TUI-stacken i onödan.
17. Sista steget i en tur skickades utan `tools`, vilket ändrade prompten från
    token 0 vid turnens största prompt. Nu behålls schemana och instruktionen
    ligger i svansen.
18. `list_dir` tog tre `stat`-anrop per post.
19. `cache_n` lästes bara i den icke-strömmande parsern, så cache-återanvändning
    rapporterades alltid som 0 % — fältet finns just för att se om en
    promptändring kostar om-prefill.
20. Symlink-kontrollen i `_slot_path` var död kod (den kördes efter `resolve()`).
21. `.format` kördes oskyddat på sparad prompttext i `/prompt try`, och `{name!r}`
    accepterades av `validate()`.
22. `grep_timeout` fanns inte som configfält (bara `getattr(..., 10)`).

## Nya tester

982 (från 945). Nya eller utökade: `test_web` (rebinding, stängd lyssnarsocket,
DNS-oberoende blocklista), `test_policy` (ny fil: långa flaggor, `find -delete`,
citat, `ui`-frågan), `test_tools` (`ui` fail-closed, egen config/state oskrivbar,
"användaren säger ja" med ett kommando som faktiskt stoppas), `test_brain`
(minnets avgränsare), `test_audit` (kedja, fyra trådar, halvskriven rad),
`test_agent` (session med `call_0`, avvisade injektioner, verktygsanrop skrivet
som text), `test_config` (binär/extra_args), `test_llm` (`cache_n` i ström),
`test_ui` (`sanitize`).

## Andra omgången: restlistan är avklarad

Allt som stod som "kvar" i första rapporten är gjort.

**Audit-kedjan är nu manipuleringsbevis.** `HMAC-SHA256` med en nyckel i
`audit.jsonl.key` (0600, skapad vid första användning), så en omskrivning kräver
nyckeln och inte bara filen. `Audit.verify()` kontrollerar att varje rad parsar,
att varje hash är den nyckeln ger för sin rad, och att ankarets sista hash finns
kvar — det senare är vad som avslöjar en kapad svans, för en trunkerad fil är
fortfarande internkonsistent. Ankaret (`audit.jsonl.anchor`) skrivs vid stängning
och var 100:e rad. `/audit verify` kör kontrollen.

Rader som skrivits före nyckeln fanns rapporteras som "predate the keyed chain
(self-consistent, not tamper-evident)" i stället för som förfalskade — på den här
maskinen 1287 av 1291 rader, vilket är rätt svar: inget är bevisat, inget är påstått.

**Stängda lager säger till.** `MemoryStore`, `Journal` och `Audit` har en
`_closed`-flagga; ett anrop efter `close()` ger `ClosedError` (eller ignoreras för
`Audit.log`) i stället för sqlite3:s `Cannot operate on a closed database`. Dubbel
`close()` fungerar fortfarande, som förut.

**Uppstarten frågar inte längre llama-server om dess version** (62 ms → 7 ms).

**Memoisering:** skills-blocket byggs en gång per skilluppsättning,
`Registry.schemas()` cachas och invalideras i `add()`, `route()` är linjär och
`_shrink_tool_results` räknar totalen en gång.

**`sanitize()` tar hela sekvenser**, inte bara ESC-byten: CSI, OSC (länkar,
urklipp), teckentabeller och C1-kontroller. `\x1b[31mred` blir `red` i stället för
`[31mred`, och en OSC 8-länk lämnar bara sin text kvar.

**Testerna skriver hela raden** i stället för en tangent per tecken: `test_term`
gick från 42,9 s till 13,6 s.

**Nya tester för det som var otestat:** signalhanterare (SIGTERM/SIGHUP),
`./config.toml` används inte implicit, `_patch` behåller kommentarer och giltig
TOML för enradiga och flerradiga arrayer, atomisk `save()` som städar sin tempfil,
journalens 0600/0700/WAL, `llm`-vakterna (`[DONE]` krävs, idle-deadline kapar inte
en frisk ström, proxylös opener), skills-vakterna (symlink, >1 MB, ogiltig UTF-8),
`read_file`s tak, `/audit verify`, stängda lager, `_closed`-beteendet och
`parse_written_call`.

## Tredje omgången: de tre sista punkterna

**Toolbaren frågar inte längre databasen per tangent.** `Runtime.memory_count()`
äger den enda avläsningen; header, sidopanel och promptrad delar den, och den
förnyas högst var 2:e sekund eller direkt efter en inskickad rad (en tur kan ha
sparat eller glömt minnen). Före: `brain.stats()` i varje rendering, vilket är
`GROUP BY` över hela `memories`, en `COUNT(*)` till och en `stat()` på filen —
0,37 ms vid 5000 minnen, och det höll butikens lås som agenttråden också behöver.
Ett trasigt `brain.db` ger nu "no memory" i 2 s i stället för en exceptionstorm.

**Tidsgränsens nåd går att korta.** `STOP_GRACE` (1,5 s), `RESEND_GRACE` och
`MARKER_GRACE` (1,0 s) är modulkonstanter i `hauhau/term.py`. Produktionen har
kvar 1,5 s — en riktig ^C på en lastad maskin behöver den, och ett skal som
kastas för tidigt kostar användaren alla exports — men de tre tidsgränstesterna
patchar dem till 0,05–0,1 s. `test_term` gick från 13,0 s till 7,8 s. En av de
nya testerna låser standardvärdena så att ingen sänker dem för testfart.

**`--version` läser inte `pyproject.toml`, och det är mätt.** Förslaget var att
hämta versionen ur filen i stället för att importera paketet. Mätt över 7 körningar:
`python -c pass` 22,9 ms, `from hauhau import __version__` 23,3 ms, `tomllib` +
filen 28,4 ms, regex på filen 26,9 ms. Att läsa filen är alltså **5 ms långsammare**
än att importera det tre rader långa paketet, så vägen ligger kvar. Flaggan svarar
på 26,8 ms mot ett interpretergolv på 22,9 ms — det finns inget kvar att tjäna.
I stället vaktas den: `tests/test_cli.py::TestVersionFlag` kör flaggan på riktigt,
kräver exakt utskrift, exit 0, att `-V` ger samma svar, att `-X importtime` inte
nämner `prompt_toolkit`, `rich`, `urllib.request` eller `hauhau.cli`, och att
`pyproject.toml`s version är paketets. Budgeten för `startup.version` skärptes
från 1500 ms till 300 ms, så en regression som drar in TUI-stacken (~200 ms) fälls.

**Nya tester (10, sviten 1004 → 1014).** `TestMemoryCountCache` (5): 30
toolbar-renderingar ger en enda fråga, header/panel/toolbar delar samma läsning,
förnyelse efter 2 s, ett kastande `brain.stats()` cachas som "no memory", och en
inskickad rad nollställer timern. `TestVersionFlag` (4): exakt utskrift, `-V` lika
med `--version`, ingen TUI-import enligt `-X importtime`, `pyproject`-versionen
lika med paketets. `test_term` (1): standardnåden är 1,5 s. Alla är
mutationstestade: den gamla toolbaren, en `from .cli import main` före flaggan och
en bumpad `pyproject`-version fäller dem.

## Kvar att göra (prioriterat, ofarligt)

1. **`registry.describe()` i headern** går samma väg som minnesräknaren nu gjorde;
   det är nästa aggregation som ligger i renderingsvägen.
2. **Textuals headless-cykel kostar ~64 ms per `pilot.press`** (en tom
   `pilot.pause()` kostar 22 ms). Det går inte att slå ihop anrop — ingen test
   trycker två specialtangenter i rad — så kvar är app-monteringen (~150 ms × 30
   i `test_dashboard`). En delad app per testklass skulle spara ~4 s men kosta
   isolering; inte gjort.
3. **`probe()` för `--profile`** startar fortfarande två subprocesser; det är
   meningen (den ska visa versionen).

## Noteringar om modellen (inte kodfel)

- Verktygsanrop är **instabila på den här GGUF-builden**: ungefär 2 av 3 triviala
  "kör kommando X" blir ett riktigt anrop, övriga skriver modellen anropet som
  text (`shell{cmd:<|"|>…<|"|>}`, `shell test3`). llama-server loggar
  `control-looking token: 50 '<|tool_response>' was not control-type`. Agenten
  fångar nu `namn{nyckel:värde}`-formen och kör den, samt nudgar vid kodblock —
  men rå text som `shell ls` kan den inte göra något åt.
- `scripts/bench.py`s promptmätning underskattar den riktiga appen: den bygger
  registret utan journal och utan skills. Med repots config är siffran 2809
  token, inte 1975.

## Så körs det om

```bash
cd /Users/johan/HauHau-CLI
.venv/bin/python -m unittest discover -s tests -q
.venv/bin/python -m ruff check .
.venv/bin/python scripts/bench.py          # --json, --gate, --only <del>
~/.local/bin/hauhau --plain "lista filerna i /tmp"
printf "/audit verify\n/quit\n" | ~/.local/bin/hauhau --plain --no-brain
```
