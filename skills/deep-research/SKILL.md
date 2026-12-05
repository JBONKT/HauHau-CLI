---
name: deep-research
description: "Lång research: en sökfråga per steg, anteckna på disk, fortsätt tills jobbet är tomt. Använd när Johan vill ha en grundlig sökning, flera källor eller en guide."
triggers: ["research", "djup", "källor", "utred", "deep"]
allowed-tools: ["job", "web_fetch", "shell", "rag_write"]
---

# deep-research

Hela sökningen får inte bo i prompten. Den bor i ett `job`.

1. Skriv frågan i en mening. Dela den i 4–8 sökfrågor, en sak per rad.
2. `job` action `start`, med titeln och raderna som `steps`.
3. `job` action `next`. Gör bara det steget.
4. `web_fetch` mot sök-URL:en (`webbsok`). Saknar sidan träfflänkar, `open` samma URL. Hämta sedan en eller två resultat.
5. `job` action `finish` med högst fem rader: vad som stod, URL, och om siffran är osäker. Klistra inte in sidan. Anropet stänger steget och ger nästa.
6. Upprepa tills svaret är att alla steg är klara.
7. Svara från anteckningarna. Motstridiga siffror behålls. En siffra utan källa märks osäker.
8. `rag_write` med en mening om det som ska finnas kvar.

Tar en tur slut innan listan är tom fortsätter nästa tur med `job` action `next`. Börja inte om.
