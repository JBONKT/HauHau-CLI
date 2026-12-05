# Snyggning och uppstädning av TUI:n — 2026-12-03

Grenen `cursor/ralph-review-loop`, arbetsträdet med det pågående Ralph-arbetet
orört. Allt nedan är mätt på den här maskinen: M1 Air, 8 GB, Python 3.15.2.

## Vad som var fel

| Fynd | Konsekvens |
| --- | --- |
| Fem kvarglömda `#region agent log`-block i `agent.py`, `tui.py` och `ralph/session.py` | Skrev ~35 kB till `/Users/johan/HauHau-CLI-1/.cursor/debug-ca515b.log` — utanför repot, i en katalog som kan saknas. Två av dem låg i renderingsvägen (`_header`, `echo`), alltså en filöppning + `json.dumps` + `time.time()` per omritning och per tangenttryck. |
| `**däck**`, `` `-q` `` och ```` ``` ```` visades råa i transkriptet | Modellen skriver Markdown hela tiden; skärmen såg ut som en .md-fil i stället för ett svar. Stream-läget renderade Markdown korrekt, helskärmsläget gjorde det inte. |
| Statusraden klipptes vid kanten | `gap = max(1, …)` gav en rad som var längre än terminalen vid smala fönster (72 tecken på 60 kolumner). En rad som spiller över flyttar layouten — det enda en fast skärm inte får göra. |
| Rubrikraden klippte chips mitt i ett ord | `ctx 16` i stället för `ctx 16k`. |
| Första skärmen var en tom ram med tre konfigrader | Ingenting förklarade vad appen är eller hur man börjar. |
| `test_the_system_prompt_lists_the_skills` röd, 5 ruff-fel | Sviten var inte grön: rubriken i `skills.py` hade ändrats (mätt promptbudget, 40 → 80 rader) men testet pekade på den gamla texten. |

## Vad som ändrades

* Debug-blocken borttagna. Inga skrivningar utanför repot kvar i källkoden
  (`grep -rn 'debug-ca515b'` ger tomt).
* `_Inline` i `tui.py`: en tillståndsmaskin som gör `**fet**`, `` `kod` ``,
  ```` ``` ```` -staket, `#`-rubriker och `- ` punkter till stilar medan texten
  strömmar. Tillståndet ligger mellan anropen, så en markör som delas mellan två
  tokens (`**dä` + `ck**`) hanteras. Inuti ett staket är texten litteral — ett
  skalkommando får inte tappa sina `*`.
* Välkomstskärm: "Ask a question, or hand it a task." plus modell, kontext,
  arbetskatalog och `/help`/`/status`. Den står kvar till första frågan, alltså
  även ovanför startnotiserna, och räknaren i nederkanten är tom så länge.
* `_bar`/`_fit_bar`: kromet är alltid exakt lika brett som terminalen. Ledtråden
  kortas först (`/help · PgUp scrolls · Ctrl-D quits` → `/help · ^D quits` → tom),
  därefter faller siffror bort — hellre en kortare rad än `prompt 11` eller `… · prom`.
  Rubriken tappar hela chips, aldrig halva.
* `CODE_HEX` (`#e0af68`) i paletten: kod ett steg varmare än accenten, så en
  snippet aldrig förväxlas med en rubrik.
* Testet i `test_skills.py` pinnar den nya rubriken i två delar (hur man laddar,
  och att indexet inte är en svarskälla), plus de fem ruff-felen rättade i sak.

## Mätningar

| Mätning | Före | Efter |
| --- | --- | --- |
| Filskrivning per omritning | 1 öppning + `json.dumps` + tidsstämpel | **0** |
| `tui.inline.2000` (2000 tokens Markdown) | — | **4,3 ms** = 2,1 µs/token (0,006 % av en 27 tok/s-ström) |
| `tui.welcome` (hel skärm, 100×30) | — | **0,03 ms** |
| `tui.repaint.400` (400 raders transkript) | — | **0,03 ms** |
| Statusradens bredd vid 30/40/60/120 kolumner | 72 tecken på 60 | **exakt lika bred** |
| `unittest discover -s tests` | 1050 tester, 1 röd | **1064 tester OK** på 27,8 s |
| `ruff check .` | 5 fel | rent |
| `scripts/bench.py` | 29 mätningar, ingen TUI | **32 mätningar, 0 över budget** |

## Verifiering

* `unittest discover -s tests -q` → 1064 tester OK, 27,8 s.
* `ruff check .` → rent. `compileall hauhau` → OK.
* `scripts/bench.py` → 32 mätningar, 0 över budget (tre nya TUI-budgetar).
* Riktig körning i pty: `printf '/quit\n' | script -q /dev/null .venv/bin/python -m hauhau`
  med `TERM=xterm-256color` → helskärmsläge, välkomstskärm överst, startnotiserna
  under, `exit=0`. Före ändringen syntes ingen välkomst alls där.
* Mutationstest: `token()` tillbaka till rå `_push` fäller
  `test_tokens_render_the_markdown_they_carry`; gamla `gap = max(1, …)` fäller
  `test_the_status_row_never_overflows` och `…_drops_a_metric_before_it_clips_one`.
  Båda återställda och gröna.
* Skärmdumpar renderade ur den riktiga layouten (`_header`, `_chat_view`,
  `_status`, `_glyph`) vid 60, 90, 96 och 100 kolumner, tomt transkript och med
  rubrik, lista, staket och verktygsrader.

## Inte gjort

* Ingenting committat: arbetsträdet innehåller det pågående Ralph-arbetet
  (38 filer, bl.a. `brain/mind.py`, `tools/computer.py`, `ralph/session.py`), och
  mina ändringar ligger i samma filer. En commit skulle bunta ihop dem.
* `system prompt v7 active` står kvar i transkriptet vid start. Det är
  information, inte brus, och togs inte bort utan att fråga.
