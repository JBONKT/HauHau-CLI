---
name: research-docs
description: "Forska fram fakta och skriv en lång .md: flera källor, behåll motstridiga siffror, ✅/⚠️/❌, tabeller, inget påhittat. Använd när Johan vill ha en .md, en guide eller djup research."
triggers: ["research", "guide", "källor", "dokumentera"]
allowed-tools: ["shell", "read_file", "write_file", "edit_file", "grep", "find", "list_dir", "rag_query", "rag_write", "note_lesson"]
---

# research-docs

Johan ber ofta om "en .md med allt om X". Kravet är **djup, spårbarhet och
noll påhitt**. En gissad artikelnummer eller momentvärde är värre än en lucka.

## Före du söker

Skriv ner två saker: frågan i en mening, och vad "komplett" betyder (vilka
avsnitt ska finnas). Kolla `rag_query` och `index.md` — en del är redan skrivet
och ska kompletteras, inte dupliceras.

## Källor (minst tre oberoende)

| Källa | Används för |
|---|---|
| `web_fetch` mot en sök-URL, sedan `open` om sidan är en bot-vägg | modeller, artikelnummer, priser, metoder |
| Repo-dokumenten (`*.md` i /Users/johan/Documents/hauhau-cli) | det som redan är verifierat |
| `shell`: `man`, `--help`, `defaults read`, `system_profiler` | lokal sanning |
| Johans egna uppgifter (bil, klass, verktyg) | det som gäller hans fall |
| `rag_query` | vad du lärt dig tidigare |

Två källor som säger samma sak är **en** källa om de kopierar varandra — leta upp
den ursprungliga (tillverkarens datablad, servicehandbok, mjukvarudokumentation).

## Skrivregler

- **Rubrik = påståendet**, första raden under varje rubrik är svaret. Ingen
  uppvärmning, ingen "i den här artikeln ska vi".
- **Tabeller** för moduler, siffror, kommandon, jämförelser. Prosa för sådant
  som hänger ihop.
- **Markera säkerhet**: ✅ verifierat (källa), ⚠️ osäkert/en källa, ❌ går inte.
- **Behåll motstridiga siffror** istället för att välja: "VCDS 250 Nm, forum 300 Nm
  — MQ250 tål 250 Nm, kör 250". Det är information, inte skräp.
- **Enheter, år, modell** på varje siffra (Nm, hk, V, A, 2018, DFSF).
- **Ingen påhittad detalj**: vet du inte pinouten, artikelnumret eller
  momentet — skriv ⚠️ ej verifierat och vad som skulle verifiera det.
- **Längd**: 100–350 rader är bra för en guide. Varje avsnitt ska gå att läsa
  ensamt.

## Spara

- Filnavn: kebab-case i repo-roten, t.ex. `caddy-obd-moduler.md`.
- Uppdatera `index.md` med en rad per dokument (ämne + vad den svarar på).
- Rör inte andras filer; komplettera den som redan finns om ämnet matchar.

## Efteråt — viktigast

Dokumentet är **djupet**, inte svaret. Skriv därför:

1. svaret i chatten i 3–5 rader,
2. `rag_write` med kärnfakta i en självständig mening (orden Johan själv
   använder — minnet är lexikaliskt),
3. `note_lesson` om du hittade något som kostade flera sökningar.

Annars läser du 300 rader igen nästa gång frågan kommer.

## Antimönster

- Påhittat artikelnummer, moment eller pinout.
- En "sammanfattning" som bara räknar upp rubrikerna.
- Dokumentet blir enda stället där svaret finns.
- Kopiera repo-dokumentet rakt av till ett nytt dokument utan att lägga till något.
