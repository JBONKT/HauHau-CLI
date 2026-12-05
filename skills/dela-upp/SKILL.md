---
name: dela-upp
description: "Dela ett långt arbete i steg och kör dem ett i taget tills listan är tom. Använd när uppgiften är för stor för ett svar eller kontexten tar slut."
triggers: ["dela upp", "steg", "för lång", "kontext", "checklist"]
allowed-tools: ["job", "read_file", "write_file", "shell"]
---

# dela-upp

En saga, ett skämt eller ett enda svar skrivs direkt. Det är inte ett jobb.

Ett långt arbete som Johan bad om (research, en checklista, flera verktygssteg) är en lista. `Job start` i svaret är inte ett anrop. Varje steg är ett verkligt verktygsanrop. Markera inte ett steg klart utan ett resultat.

1. Skriv stegen så att varje rad kan göras och kollas för sig.
2. `job` action `start` med en rad per steg.
3. `job` action `next`. Gör bara den raden.
4. `job` action `finish` med resultatet i några rader. Det stänger steget och ger nästa.
5. När alla steg är klara, svara från anteckningarna.

Slutar turen mitt i listan är jobbet kvar på disk. Nästa tur börjar med `job` action `next`, inte med en ny plan.

Lägg inte hela filen, sidan eller loggen i svaret. Sökvägen och det som ändrades räcker.
