---
name: zsh-fallgropar
description: "zsh och BSD-verktyg på macOS: globning, citattecken, heredoc, grep/find/sed som inte är GNU. Använd när ett skal-kommando ger 'no matches found', 'bad pattern' eller ett tomt svar."
triggers: ["zsh", "no matches found", "bad pattern", "bsd", "glob", "heredoc", "sed -i", "date -d"]
allowed-tools: ["shell", "read_file", "grep", "find"]
---

# zsh-fallgropar

**Johans terminal är zsh** (och macOS-verktygen är BSD, inte GNU). Ditt eget
`shell`-verktyg kör däremot `bash -lc` — samma fällor gäller, men zsh dör på en
oklippt glob medan bash skickar den vidare som en literal sträng. Citera därför
alltid mönstret, oavsett skal. Tre fel jag gjort om och om igen:


## 1. `no matches found: --include=*.py`

zsh försöker expandera `*.py` **innan** kommandot körs. Finns ingen matchning
dör hela raden (`no matches found`) och `grep` får aldrig chansen. I bash blir
det tyst värre: mönstret skickas som en literal sträng och `grep` tolkar den som
ett filnamn.

```sh
grep --include=*.py -rn foo .      # ← dör i zsh
grep --include='*.py' -rn foo .    # ← citattecken löser det
grep -rn --include '*.py' foo .    # ← eller mellanslag
```

Samma sak för `find . -name *.md` → citera mönstret: `-name '*.md'`.
En omedveten glob kan också **expanderas till fel filer** i stället för att dö —
`sed -i s/a/b/ *.toml` träffar bara första filen om bara en matchar.

## 2. Heredoc: citera avgränsaren

```sh
python3 - <<'PY'   # '$' och '\' hålls literala — det du vill i 9 fall av 10
python3 - <<PY     # skalet expanderar $variabler, backticks och \
```

Citattecknen runt `PY` är skillnaden mellan att skriva kod och att skicka kod
genom skalexpansion. Backslash inuti `<<'PY'` behöver bara escapas för Python.

## 3. BSD-flaggor som inte finns

| GNU vana | macOS i stället |
|---|---|
| `sed -i 's/a/b/' f` | `sed -i '' 's/a/b/' f` (annars tolkas `s/a/b/` som filnamn) |
| `date -d '2026-01-01'` | `date -j -f '%Y-%m-%d' '2026-01-01' +%s` |
| `grep -P` | inte alls — använd `perl -ne` eller `grep -E` |
| `stat -c %s` | `stat -f %z` |
| `ls --color=auto` | `ls -G` |
| `readlink -f` | `realpath` (finns) eller `cd … && pwd -P` |
| `xargs -r` | `xargs` utan `-r`; BSD kör ändå bara när det finns indata |

`jq`, `rg` och `fd` **finns inte** installerade — använd `python -m json.tool`,
`grep -R` och `find`.

## 4. Så felsöker du raden

1. Läs felmeddelandet: `no matches found` = zsh-glob, inte ett trasigt verktyg.
2. Kör om med **citattecken runt mönstret** innan du ändrar något annat.
3. Tomt svar utan fel? Lägg till `; echo "exit=$?"` — ett filter som inte
   matchar ger exit 1 och ingen utdata.
4. Rörigt citattecken? Skriv kommandot i en heredoc med `<<'SH'` och kör den.

Kostade tre misslyckade `grep` i rad innan mönstret satt — citera först, felsök
sedan.
