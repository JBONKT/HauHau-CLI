---
name: webbsok
description: "Sök på internet från den här datorn: web_fetch mot en sök-URL, sedan open i webbläsaren om sidan är en bot-vägg. Använd när Johan säger sök, google, duckduckgo eller internet."
triggers: ["sök", "google", "duckduckgo", "internet"]
allowed-tools: ["web_fetch", "shell"]
---

# webbsok

Det finns inget `web_search`. Sökningen körs på den här datorn.

## Anrop

`web_fetch` med en riktig http(s)-URL. Mellanslag i frågan blir `+`.
En sökning är Google, om han inte namnger en annan motor.

- Google: `https://www.google.com/search?q=ORD+ORD&hl=sv`
- DuckDuckGo, bara om han säger det: `https://html.duckduckgo.com/html/?q=ORD+ORD`

Hämta inte `https://www.google.com` utan fråga. Skicka inte orden som `url`.

## Efter hämtningen

Läs länkarna i texten. `web_fetch` sedan en eller två resultatadresser (http eller https). Svara med det som stod på sidan.

Saknar sidan träfflänkar är det en bot-vägg, inte en tom sökning. Säg inte att det inte fanns något. Kör då:

```
open 'SAMMA-URL'
```

Säg att webbläsaren på datorn är öppen på sökningen. Fråga inte vilken sajt.
