---
name: dator
description: "Styr mus och tangentbord på den här Macen: se fönstret, klicka, skriv, tangenter. Använd när Johan ber om att klicka, skriva eller styra skärmen."
triggers: ["mus", "tangentbord", "klicka", "skärm", "computer"]
allowed-tools: ["computer"]
---

# dator

`computer` styr datorn framför Johan. Ett anrop är en handling. Inget spelas in i bakgrunden.

1. `computer` action `see`. Läs app, fönster och punkterna `@ x,y`.
2. Klicka på en punkt från `see`, eller `type` en kort text, eller `key` (`return`, `tab`, `escape`, `cmd+c`).
3. `see` igen om fönstret ändrades. Gissa inte en koordinat.

Använd inte `computer` för att slå upp en fil, ett faktum eller en webbsida. Det är `shell`, `read_file` och `web_fetch`.

Vägrar macOS är det Accessibility för terminalen som kör hauhau. Säg det. Hitta inte på att klicket gick fram.
