# HauHau:s databas — optimering och migreringsanalys

> Mätt 2026-11-29 på användarens Mac (Apple Silicon, APU-disk) mot den **riktiga**
> `~/.hauhau/brain/brain.db` (181 minnen, 164 kB) samt mot kopior med 2 000 / 20 000 /
> 100 000 rader. Alla siffror går att reproducera (§ 8).

---

## 0. Domen

**Stanna på SQLite.** Databasen är inte flaskhalsen — den är, i det här användningsfallet,
snabbare än något nätverksbundet alternativ kommer att vara, och den ligger i en fil som följer
med i en backup.

Det som **var** fel var fem inställningar, inte databastekniken. De är åtgärdade (§ 2) och
effekten är 6× på skrivningar och 20× på den läsning som kördes vid varje minnesskrivning.

Den enda punkten där SQLite slutar räcka är om **embeddings slås på** — då är den nuvarande
implementationen en Python-loop över *alla* rader, och då tar en fråga **356 ms vid 20 000
minnen och 2,0 s vid 100 000**. Det är den verkliga migreringstriggern (§ 5).

---

## 1. Vad som mättes

| Databas | Storlek | Rader | Schema |
|---|---|---|---|
| `brain/brain.db` | 164 kB | 181 minnen | `memories` + FTS5 (`porter unicode61`) + 2 index |
| `journal/journal.db` | 80 kB | 50 events | `events` + FTS5 + 3 index + cursors/state |

Före åtgärd: `journal_mode=delete`, `synchronous=FULL`, `cache_size=2 MB`, ingen
`busy_timeout`, ingen statistik (`sqlite_stat1` tom).

---

## 2. Vad som ändrades

| # | Ändring | Var | Varför |
|---|---|---|---|
| 1 | **WAL + `synchronous=NORMAL`** | `brain/store.py`, `journal.py` | Varje commit fsyncade två gånger. WAL låter dessutom en läsare läsa medan en skrivare skriver — viktigt när appen, cron-skripten och jag själv öppnar samma fil |
| 2 | **`busy_timeout=5000`** | samma | Två processer som skriver samtidigt ska vänta på sin tur i stället för att krascha med "database is locked" |
| 3 | **Index på `last_used_at` och `created_at`** | `store.py` SCHEMA | Båda hetaste läsningarna sorterade **hela tabellen** med temporärt B-träd. `write()`:s dedupe-fönster (`ORDER BY last_used_at DESC LIMIT 400`) kördes vid **varje** minnesskrivning |
| 4 | **FTS-rebuild bara när indexet faktiskt är ur takt** | `store.py` | Koden körde `INSERT INTO memories_fts(memories_fts) VALUES('rebuild')` vid **varje öppning** — 24 ms vid 20 000 rader, i onödan, eftersom triggarna redan håller indexet aktuellt |
| 5 | **`PRAGMA optimize` + `wal_checkpoint(TRUNCATE)` vid stängning** | båda | Uppdaterar planerarens statistik bara där det behövs (0,4 ms) och lämnar ingen stor `-wal`-fil efter sig |

Allt migreras automatiskt: `CREATE INDEX IF NOT EXISTS` körs vid öppning, och
`journal_mode=WAL` är persistent i filen. **Ingen dataformatering ändrades** — inga tabeller,
kolumner eller FTS-tokenizers rördes, så en gammal `brain.db` fungerar oförändrad.

---

## 3. Effekt — före och efter

Uppmätt på samma 20 000-radersdatabas:

| Mätning | Före | Efter | Vinst |
|---|---|---|---|
| Skrivning (commit) | 1,08 ms | **0,17 ms** | **6×** |
| `write()` totalt (SQL + dedupe) | 3,2 ms | **2,3 ms** | 1,4× |
| Dedupe-frågan (`ORDER BY last_used_at`) | 2,17 ms | **0,24 ms** | **9×** |
| `recent()` | 1,70 ms | **0,07 ms** | **24×** |
| Sökning (BM25, k=5) | 3,6 ms | 4,0 ms | oförändrad |
| Öppning | 30 ms | 12 ms | 2,5× |
| FTS-rebuild per öppning | 24 ms | **0 ms** | borta |

På den riktiga databasen (181 rader): öppning 2,2 ms, sökning 0,36 ms, `-wal`-filen
checkpointad till noll vid stängning.

---

## 4. Hur det skalar

Med de nya inställningarna:

| Rader | Öppning | `write()` | Sökning | `recent()` |
|---|---|---|---|---|
| 2 000 | 2,3 ms | 2,31 ms | 0,73 ms | 0,06 ms |
| 20 000 | 11,9 ms | 2,28 ms | 4,05 ms | 0,08 ms |
| 100 000 | 57,8 ms | 2,36 ms | 18,8 ms | 0,07 ms |

Två saker är värda att notera:

- **`write()` är platt** (2,3 ms) oavsett tabellstorlek. Dedupe-fönstret är kapat till 400
  rader, så kostnaden är konstant — det är en bra design som nu också har rätt index.
- **Sökningen växer linjärt** (0,7 → 18,8 ms) eftersom BM25 rankar 64 kandidater och slår upp
  dem. Vid 100 000 minnen är det fortfarande under en bildruta.

Öppningstiden (58 ms vid 100k) är engångskostnad per process och kommer från
`_repair_rows()`, som går igenom tabellen. Det är först vid ~1 M rader den blir störande.

---

## 5. När SQLite **inte** räcker — de tre trösklarna

### Tröskel 1: embeddings påslagna (den enda som är nära)

`search()` har en vektorgren som, när den används, läser **alla** embedding-blobbar och räknar
cosinus i Python. Uppmätt ensam:

| Rader (384 dim) | Data läst | Cosinus i Python |
|---|---|---|
| 1 000 | 1,5 MB | 18,7 ms |
| 5 000 | 7,7 MB | 87 ms |
| 20 000 | 30,7 MB | **356 ms** |
| 100 000 | 154 MB | **2 021 ms** |

`[brain] embeddings_url` är **avstängt i dag**, så det här kostar ingenting nu. Men:

> **Så fort embeddings slås på är den praktiska gränsen ~5 000–10 000 minnen.** Vid 20 000
> tar varje fråga en tredjedels sekund, vid 100 000 två sekunder.

**Gör det här först, i den ordningen** (billigast först — ingen migrering krävs):

1. **Begränsa kandidatmängden.** Kör FTS först, och räkna cosinus bara på de ~64 träffarna
   i stället för alla rader. Tio rader kod, och gränsen flyttas från 5 000 till 100 000+.
   Det är den enda ändring jag skulle göra innan man ens pratar om en annan databas.
2. **`sqlite-vec`** om man vill ha riktig ANN i samma fil — ett tillägg, inte en migrering.
   `sqlite-vec` ger KNN-index i SQLite; datan, transaktionerna och backupen är oförändrade.
3. Först därefter är **pgvector/Postgres** ett samtal — och då handlar det om något annat än
   prestanda (§ 5.3).

### Tröskel 2: flera skrivare över tid

WAL ger en skrivare i taget (köade via `busy_timeout`). Det räcker för appen + cron + en
manuell session. Det slutar räcka när:

- flera **personer** använder samma minne,
- eller samma minne ska synkas mellan **flera enheter**.

Då är problemet inte SQLite utan att en fil inte är en tjänst. Migrera i så fall till
**Turso/libSQL** (samma SQL-dialekt, replikering) eller **Postgres** — och gör det för
synkroniseringens skull, inte för hastigheten.

### Tröskel 3: journalen som analysmaterial

`journal.db` har 50 events och index på `ts`, `kind`, `people` + FTS5. Den växer med
mejl/meddelanden/kalender — kanske 50 000–500 000 rader över år. Det är fortfarande inget
problem för SQLite.

Men om du börjar ställa **analytiska** frågor över flera år ("hur många möten med X per
kvartal", aggregeringar över 500 000 rader) är rätt svar inte att byta livet-databas — det är
att lägga en **DuckDB-fil som läses från SQLite** för den analysen. Två databaser, två syften.

---

## 6. Beslutstabell

| Behov | Databas |
|---|---|
| En användare, en maskin, < 1 M rader (dagens läge) | **SQLite — stanna** |
| Embeddings med < 10 000 minnen | SQLite + kandidatbegränsning (§ 5.1) |
| Embeddings med > 10 000 minnen | **sqlite-vec** (samma fil, inget att migrera) |
| Flera användare eller enheter i synk | Turso/libSQL eller Postgres + pgvector |
| Analytik över år av journal | DuckDB ovanpå exporten, inte som livet-DB |
| Nyckel/värde-cache med TTL | SQLite duger; Redis är inte motivation nog på en laptop |

---

## 7. Vad jag **inte** ändrade, och varför

| Sak | Varför inte |
|---|---|
| `VACUUM` | Kräver exklusiv låsning; appen kan köra. Kör den när appen är stängd om filen någonsin blir stor. Vid 172 kB är den meningslös |
| `page_size` | 4 096 är rätt för den här storleken; att ändra kräver omskrivning av filen |
| `mmap_size` | Marginell vinst på en fil under 1 MB, och macOS kan inte mappa lika fördelaktigt som Linux |
| `compact()`-schema | Dedupe körs redan vid `write()`; en periodisk `compact()` är en städning, inte en optimering. Kan läggas på en veckocron om raderna börjar lukta dubbletter |
| `~/.hauhau/brain/memory.db` (0 byte) | Rester från det gamla filnamnet. Ofarlig, men kan tas bort — **säg till, jag rör den inte oombedd** |
| `people LIKE '%namn%'` i journalen | Kan inte indexeras meningsfullt; `people` är en kommaseparerad sträng. Skulle kräva en kopplingstabell — inte värt det vid 50 rader |

**En varning som hör hit:** WAL fungerar inte på nätverksfilsystem (SMB/NFS) och är inte
lämpligt om `data_dir` ligger i en synkad molnmapp som skrivs av flera datorer. Ligger
`~/.hauhau` lokalt — vilket det gör i dag — är WAL rätt. Flyttas den till en nätverksenhet ska
`journal_mode` tillbaka till `delete`.

---

## 8. Så reproducerar du mätningarna

```bash
# snabb koll på inställningar, index och storlek
sqlite3 ~/.hauhau/brain/brain.db \
  "pragma journal_mode; select name from sqlite_master where type='index';"

# frågeplanerna som drev ändring 3 (SKA INTE innehålla "TEMP B-TREE")
sqlite3 ~/.hauhau/brain/brain.db \
  "explain query plan select id, text from memories order by last_used_at desc limit 400;"

# hela sviten, inklusive de fyra nya testerna för inställningarna
.venv/bin/python -m unittest discover -s tests -t . -q
```

Testerna som låser beteendet ligger i `tests/test_brain.py::TestStoreTuning`:
WAL + `synchronous=NORMAL` + `busy_timeout`, att båda sorterande frågorna använder index,
att FTS-rebuild hoppas över när indexet stämmer, och att stängning checkpointar loggen.

---

## 9. Källor

- SQLite-dokumentationen: *Write-Ahead Logging*, `PRAGMA optimize`, `busy_timeout`,
  `wal_checkpoint`, FTS5 external content och `bm25()`
- Egna mätningar enligt § 8 (2 000 / 20 000 / 100 000 rader, samma maskin, samma schema)
- `sqlite-vec` (Alex Garcia) — ANN-tillägg för SQLite, för § 5.1 punkt 2
