---
name: effektiv-kod
description: "Skriv effektiv Python-kod: rätt datastruktur, snåla loopar, caching, inga onödiga beräkningar, minsta I/O — mät före och efter. Använd när kod ska bli snabbare, billigare eller vid profilering, prestanda, seg loop."
triggers: ["prestanda", "profilera", "profile", "optimera", "optimize", "performance", "cprofile", "timeit", "snabbare"]
allowed-tools: ["shell", "read_file", "write_file", "edit_file", "grep", "find", "list_dir", "rag_query", "note_lesson"]
---

# effektiv-kod

Fem regler, i den ordning de ger vinst. Källa: Sigma School, *5 tips for writing
efficient code* (2023) — här översatta till Python och den här maskinen.

## Regel 0 — mät först

Ingen optimering utan ett tal före och ett efter. Annars vet du inte om koden
blev snabbare eller bara annorlunda.

| Fråga | Verktyg |
|---|---|
| Var går tiden? | `.venv/bin/python -m cProfile -s cumtime script.py \| head -20` |
| En enskild funktion | `python -m timeit -s 'import x' 'x.f()'` |
| Går SQL-frågan på index? | `EXPLAIN QUERY PLAN …` — leta efter `SCAN`, inte `SEARCH` |
| Hur stor är filen/dir:n? | `du -sh`, `wc -l` |

Tumregel: under 20 % vinst är det inte värt mer kod. Läsbarhet är också prestanda.

## 1. Rätt algoritm och datastruktur

Den största vinsten sitter nästan alltid här, inte i mikrotricks.

- Uppslag i en lista → `set`/`dict`: `x in lista` är O(n), `x in mängd` är O(1).
- Sorterad data du söker i → `bisect` i stället för egen loop.
- Alltid "minst/mest" medan du bygger → `heapq`.
- Filtrera i SQL (`WHERE`, index) i stället för att hämta 10 000 rader och
  filtrera i Python. Samma sak för FTS: låt `MATCH` göra jobbet.
- Räknar du förekomster → `collections.Counter` i stället för nästlad loop.

## 2. Snåla loopar

- Lyft ut det som är konstant: kompilera regex, slå upp attribut, räkna ut
  gränser **en gång** före loopen, inte per varv.
- `for rad in rader` slår `for i in range(len(rader))` — index-aritmetik är
  betald i både tid och läsbarhet.
- Avbryt tidigt: `break` när svaret är funnet, `any()`/`all()` när du bara
  behöver ett ja/nej, `return` inuti loopen i stället för en flagga.
- Bygg inte en lista du bara ska iterera över — generator, eller skriv direkt
  till filen.
- `"".join(delar)` slår `s += del` i en loop (varje `+=` skapar en ny sträng).

## 3. Caching — med en nyckel som kan bli fel

- Rena funktioner: `functools.lru_cache(maxsize=…)`. Mät träffkvoten innan du
  litar på den.
- Dyrt block som sällan ändras: räkna om bara när indata ändras. Exempel i
  repot: `Agent._memory_context` återanvänder minnesblocket tills antalet minnen
  ändras — det håller prompt-prefixet byte-identiskt för llama-servers
  prefix-cache (`--cache-reuse`).
- Skriv alltid ner **vad som invaliderar** cachen i en kommentar. En cache utan
  invalideringsregel är en bugg som returnerar gamla svar.
- Cacha inte verktygsresultat som ändras varje tur: då betalar du både miss och
  skrivning.

## 4. Inga onödiga beräkningar

- Short-circuit: ordna `and`/`or` så det billiga och oftast falska kommer först;
  `if inte_finns(x) and dyrt(x)` sparar hela det dyra anropet.
- Förberäkna utanför loopen; förberäkna en tabell en gång i stället för att
  räkna samma sak 1 000 gånger.
- Regex: `re.compile` på modulnivå, aldrig i en loop.
- Undvik round-trip-format i het kod: `json.loads(json.dumps(x))` för att
  "kopiera" en dict är 100× dyrare än `dict(x)` / `copy.deepcopy` när det behövs.
- Låt bli att formatera text som ingen läser (debug-strängar som byggs ändå).

## 5. Minsta möjliga I/O

I/O är sekunder, CPU är millisekunder.

- Läs en fil **en gång** och arbeta i minnet — inte `open()` per rad.
- Skriv en gång: bygg upp, sedan en `write` (eller `writelines`). Öppna filen i
  läs-/skrivläge med buffert, inte i en loop.
- SQLite: `executemany` + en transaktion slår 1 000 enskilda commits. Repots
  `brain/store.py` och `journal.py` kör WAL, `synchronous=NORMAL` och
  checkpoint vid stängning av exakt detta skäl.
- Nätverk är I/O: varje llama-server-anrop är en tur. Batcha oberoende
  verktygsanrop i samma steg i stället för att göra tre turer.
- `find`/`grep` över hela hemkatalogen är I/O — scopa sökvägen (se `path-scope`).

## Antimönster

- Optimera utan mätning, eller mäta en gång och anta resten.
- Cache utan invalidering, eller med en nyckel som inte täcker indata.
- Offra läsbarhet för 5 % — nästa ändring kostar mer än vinsten.
- "Effektivisera" genom att hoppa över felhantering; felvägen är den dyraste
  koden av alla.

## Efteråt

Hittade du den verkliga flaskhalsen? `note_lesson("Prestanda i X satt i Y; åtgärd Z")`
så kostar nästa profilering en `rag_query`.
