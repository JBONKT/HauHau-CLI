---
name: minne
description: "Hur Hauhau-minnet fungerar: korttid, långtid, CORE, replaces, /sleep. Använd när frågan gäller minne, rag_query, rag_write eller vad som ska sparas."
triggers: ["minne", "rag_write", "rag_query", "kom ihåg", "glöm"]
allowed-tools: ["rag_query", "rag_write", "note_lesson"]
---

# minne

Två lager. Blanda inte ihop dem.

## Korttid

SQLite, `tier=short`. Varje tur söker den här först och lägger in högst 5 träffar, 2000 tecken. `/prune` får ta bort rader som aldrig återanvänts. Här hör tillfälliga episoder hemma.

`rag_query` utan `tier` söker korttid. Hittar den inget går den vidare till långtid.

## Långtid

`tier=long`, plus en Markdown-fil i `~/.hauhau/mind/long/<id>.md`. `/prune` rör den inte. Den åldras inte i sökningen. Öppna mappen `~/.hauhau/mind` som ett Obsidian-valv om du vill se filerna.

`/promote <id>` flyttar en rad dit. `rag_query` med `tier=long` söker bara där. `tier=all` söker båda.

## Alltid i prompten

`~/.hauhau/mind/CORE.md` läses in varje tur. Stående fakta (repo, ton, hur minnet används) ska stå där, inte som en femte träff. Redigera filen. Skriv inte om den med ett verktyg om inte Johan bett om det.

## Skriva

`rag_write` med en mening. En rättelse ska ha `replaces` satt till id:t på den gamla raden. Den gamla stängs och döljs. Den raderas inte. Skriv inte en andra mening som säger emot den första.

`note_lesson` är för en procedur som just fungerade. Lagra inte ett misslyckat verktygsanrop.

## Länkar och sömn

En träff drar med högst två rader den länkar till. `replaces` skapar den länken. `/sleep` slår ihop tre eller fler liknande episoder till en semantisk långtidsrad. Ingen modell anropas.

## Sökning

Nyckelord först, alltid. Vektorer räknas bara om `[brain] embeddings_url` är satt, och raden finns redan innan vektorn är klar.
