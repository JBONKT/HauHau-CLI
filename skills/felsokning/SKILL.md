---
name: felsokning
description: "Systematisk felsökning: läs felet ordagrant, minimal repro, en variabel i taget, hypotes, verifiera med samma kommando. Använd när något kraschar, inte startar eller ger fel svar."
triggers: ["felsökning", "felsokning", "kraschar", "crash", "traceback", "debug", "debugging", "krash"]
allowed-tools: ["shell", "read_file", "grep", "find", "list_dir", "rag_query", "note_lesson", "skill"]
---

# felsokning

Gissa inte — **isolera**. En liten modell löser fel genom att minska ytan, inte
genom att prova många saker på en gång.

## Fem regler

1. **Läs felet ordagrant.** Citera den enda rad som förklarar det. Ofta står
   svaret där: `ModuleNotFoundError: hauhau`, `port 8080 upptagen`,
   `Permission denied`, `No such file`.
2. **Minimal repro först.** Ett kommando, en test, en fil. Kan du inte repetera
   felet kan du inte veta att det är fixat.
3. **En variabel i taget.** Ändra en sak, kör om, jämför, ändra nästa. Halvera
   sökytan hellre än att rada upp fem möjliga orsaker: kommentera bort halvan,
   `git bisect`, kör bara det testet.
4. **Skriv hypotesen som en mening du kan motbevisa**: *"X för att Y."* Fixar du
   något som inte följer av orsaken är det tur, inte kunskap.
5. **Fixa orsaken, verifiera med samma kommando.** Kör om exakt det som
   misslyckades, och läs utdata innan du säger att det är löst.

## Första sonden per symptom

| Symptom | Första kommando |
|---|---|
| Boten svarar inte / dog | `pgrep -fl "hauhau\|llama-server"`, `tail -20 ~/.hauhau/logs/server.log` |
| Modellen svarar inte | `curl -s -m 3 http://127.0.0.1:8080/health` |
| Märkligt beteende, verktyg som vägrar | `tail -40 ~/.hauhau/logs/audit.jsonl` |
| Ett test rött | kör bara det: `.venv/bin/python -m unittest tests.test_x.TestY -v` |
| Import/`No module` | fel tolk — använd `.venv/bin/python` |
| `pyte` saknas i pty-check | `.venv/bin/pip install pyte` |
| Segt, varmt, tomt minne | `ps -o rss,pcpu -p PID`, `df -h`, `vm_stat` |
| Port upptagen | `lsof -nP -iTCP:8080` |
| Filen "finns inte" | `pwd`, absolut sida, se `path-scope` |

## Repo-fakta som ofta är orsaken

- Interpreter: **`.venv/bin/python`** — aldrig `python3` på PATH.
- Repo: `/Users/johan/Documents/hauhau-cli`. Data: `~/.hauhau`.
- Lint/kontroll: `ruff check hauhau tests scripts`, `unittest discover -s tests -t . -q`,
  `scripts/screen_ui_check.py`, `scripts/tui_check.py`.
- Källfiler kan vara **mid-write** av boten själv: mtime senaste två minuterna +
  symbol som inte importerar = skriv om, rapportera inte som trasigt.

## Efter två misslyckade försök

Byt metod, eller stanna och säg: *vad jag vet, vad jag försökte, vad som
blockerar, vad jag behöver*. Upprepa aldrig samma anrop och hoppas.

## Avsluta alltid med

`note_lesson("Orsaken till X var Y; fixa med Z")` — så kostar samma fel en
`rag_query` nästa gång istället för tio verktygsanrop.
