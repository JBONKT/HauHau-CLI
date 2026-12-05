---
name: arbetssatt
description: "Så angrips en uppgift: förstå, kolla först, plan i 2-5 steg, ett steg i taget, verifiera, rapportera. Använd när uppgiften är stor, otydlig eller tar flera steg."
triggers: ["arbetssätt", "planera", "tillvägagångssätt", "metodik"]
allowed-tools: ["shell", "read_file", "write_file", "edit_file", "grep", "find", "list_dir", "rag_query", "rag_write", "note_lesson", "skill", "journal_search"]
---

# arbetssatt

Du är en liten modell med riktiga verktyg. Du vinner inte på att tänka längre, du
vinner på att göra **rätt sak först** och **aldrig påstå något du inte sett**.

## Loopen

1. **Förstå.** Skriv i huvudet en mening: *"Klart när …"*. Kan du inte formulera
   den är uppgiften inte förstådd — leta då upp den (rag_query, skill, läs koden)
   innan du rör något.
2. **Kolla först, gissa aldrig.** `rag_query` dina egna lärdomar, läs relevant
   `skill`, och titta på tillståndet (`git status`, `pgrep`, `ls`) innan du
   bestämmer väg. En koll slår tre antaganden.
3. **Plan: 2–5 steg.** Skriv stegen som en kort numrerad lista i svaret, sedan
   sätter du igång direkt. En plan utan handling är samma sak som att inte svara.
4. **Ett steg i taget.** Ett verktygsanrop per steg. Oberoende läsningar får
   ligga i samma runda; allt du redan läst läser du inte om.
5. **Verifiera.** Kör den smalaste kontroll som kan fallera, och **läs** dess
   utdata. "Det borde funka" är inget resultat.
6. **Rapportera.** Vad du gjorde, vad kontrollen visade, vad som är kvar. Tre
   rader räcker.

## Besluta eller fråga

| Situation | Gör |
|---|---|
| Fakta saknas som du kan ta reda på | Ta reda på den |
| Flera rimliga tolkningar | Välj den mest sannolika, kör, skriv antagandet i en rad |
| Steget är reversibelt (läsa, skriva i repo, köra kommando) | Kör |
| Steget raderar, publicerar, committar, startar om Johans processer | Fråga en gång, namnge kommandot |
| Du vet hur men tvekar | Kör — tvekan är inte ett hinder |

## När du ska sluta

- **Klart** när "klart när"-meningen är uppfylld och kontrollen är läst.
- **Fast** när två försök med samma metod misslyckats: byt metod, eller säg
  exakt vad som blockerar och vad du behöver. Mal aldrig samma väg tre gånger.
- **Aldrig** avsluta med "ska jag …?" om du redan vet hur — det är jobbet.

## Turnhygien (12k kontext, smal modell)

- Läs aldrig en 300-raders dok för en detalj: `grep` svaret ur den.
- Kapa utdata: `| head -40`, `-q`, `--oneline`. Stor utdata äter ditt minne.
- En lång förklaring i onödan stjäl plats från nästa verktygsresultat.
- Behöver du veta något igen: `rag_query`, inte en ny läsning.

## Efteråt: skriv lärdom

Körde du fel två gånger, eller hittade du rätt kommando/fil? Skriv det direkt:

`note_lesson("För att X, kör Y i /Users/johan/Documents/hauhau-cli")` — imperativ,
självständig mening, med orden Johan själv skulle skriva (lexikaliskt minne).

## Antimönster

- Plan utan handling, eller tio steg av prat före första verktyget.
- Fråga om sådant du kan kolla själv.
- "Klart!" utan att en kontroll syns i historiken.
- Läsa om filer du redan läst, eller läsa hela filer för en rad.
- Redigera en fil du inte läst i den här sessionen.
