# Fördjupning: vad du konkret kan göra med D8W på din Caddy

> Research 2026-11-29. Bygger på **XTOOL:s egen D8-manual (v6.9, samma plattform som D8W)**,
> XTOOL:s funktionslista, VAG-dokumentation om styrda funktioner, och VAG:s modulstruktur för
> PQ25. Kompletterar [xtool-d8w-caddy-guide.md](xtool-d8w-caddy-guide.md) — den här filen
> handlar om **gränsen för vad verktyget når på just din bil**, inte om hur du klickar.
>
> ⚠️ = måste testas på din bil; verktygets djup per modul varierar med mjukvaruversion.

---

## 1. Vad "VAG Guidance" faktiskt betyder

XTOOL:s **VAG Guidance** (styrda funktioner) är inte en egen funktion — det är ett
**arbetssätt**: verktyget identifierar ECU-varianten och kör sedan en förprogrammerad,
flerstegs sekvens med instruktioner, kontroller och progressbar i stället för att du ska välja
kanal och grupp själv.

Typiska styrda flöden på VAG:

- moduladaptioner och kodning (slå på/av funktioner, retrofit)
- priming/luftning (bränslepump, bromsar, DPF-regenerering)
- kalibreringar (**styrvinkel, gasspjäll, EGR-ventil, turboaktuator**)
- specialfunktioner (växelaktuator, DSG-koppling, nyckelkodning)

**Men** — och det här är den viktiga brasklappen från VAG-litteraturen: *"Not all tools labelled
VAG-compatible offer full guided functions. Always check your tool's supported list."*
XTOOL:s egen sida säger dessutom att **VAG Guidance varit tillfälligt avstängd i USA**. Alltså:
funktionen finns i produkten, men **dess omfattning per modul är det du ska testa** (§ 4).

---

## 2. Vad som är dokumenterat i XTOOL:s egen manual

Manualen för D8 (v6.9) har egna kapitel för dessa specialfunktioner — D8W delar plattform:

| Kapitel | Funktion |
|---|---|
| 5.1 | **ABS Bleeding** |
| 5.2 | **Oil Reset** (serviceintervall) |
| 5.3 | **EPB** (elektronisk parkeringsbroms) |
| 5.4 | **SAS** (styrvinkelkalibrering) |
| 5.5 | **BMS Reset** (batterihantering) |
| 5.6 | **Injector Coding** |
| 5.7 | **DPF Regeneration** |
| 5.8 | **TPMS Reset** |

Plus det som alltid finns: **ECU-information, läs/rensa koder, live-data, aktiveringstest
(actuation test), specialfunktion, kodning**, samt **Report / Replay / File Manager / Update**.

D8W:s marknadsförda lista är längre (42+) och innehåller bl.a. **AdBlue-reset, EGR-relearn,
VGT-relearn, start/stopp-reset, kam-/vevaxelsensor-inlärning, växellådsadaption,
kylvätskebyte, transportläge**. Vilka av dem som är upplåsta **för din bilprofil** ser du
först i menyn.

---

## 3. Kapacitetsmatris för din Caddy (PQ25, EDC17C64)

| Funktion | Troligen tillgänglig? | Kommentar |
|---|---|---|
| **AutoScan alla moduler** | **Ja** | Grunden. PQ25 har UDS-moduler (ESP 9.0i m.fl.) som verktyget hanterar |
| **ECU-info (HW/SW/delnr/VIN)** | **Ja** | Motsvarar VCDS "Advanced ID". Bra för att bekräfta EDC17C64 och delnummer |
| **Läs/rensa felkoder + freeze frame** | **Ja** | Freeze frame är underskattat: varvtal/last/temp *när* felet hände |
| **Live-data per modul** | **Ja** | VAG-användare rapporterar att XTool läser t.ex. DSG-temp — djupet är relevant |
| **Actuation test (dubbelriktat)** | **Ja, men färre än på MQB** | PQ25-moduler har färre ställdon. Testa: bränslepump, kylfläkt, EGR-ventil, turboaktuator, AC-koppling |
| **Lång kodning (byte/bit)** | **Delvis** ⚠️ | Fungerar på 09/03/17, men editor kan vara förenklad jämfört med VCDS. **Fota originalet** |
| **Adapteringskanaler (kanal 1–255)** | **Osäkert — nyckelfrågan** ⚠️ | PQ25 är kanalbaserad på gammalt vis. Om D8W bara visar UDS-adaptioner tappar du djupet. **Testa detta först (§ 4, test 6)** |
| **ABS-luftning** | **Ja** (kräver kod `40168`) | Förstahandskandidat att testa — tydligt resultat, låg risk |
| **SAS-kalibrering** | **Ja** | Efter camberändring: kör rakt fram, sedan kalibrera |
| **Injector Coding** | **Ja** | Kontrollera att befintlig kod stämmer med spridaren — ändra bara vid byte |
| **DPF-regenerering** | **Ja** | Men filtret ska ändå bort på din bil — se [egr-dpf-adblue-bana.md](egr-dpf-adblue-bana.md) |
| **BMS/batteriregistrering** | **Ja** (modul 61) | Viktigt: **fel kodat batteri stänger av start/stopp** |
| **Start/stopp-reset** | **Ja** | Efter batteribyte eller om S/S beter sig illa |
| **AdBlue/SCR-reset** | **Ja** (din bil har SCR, 9 l) | Användbart om systemet sitter kvar |
| **EPB** | **Nej** | Din bil har manuell handbroms |
| **Nyckel/immo** | **Nej** | Kräver ODIS + GeKo |
| **ECU-flash** | **Nej** | `Online Programming: N` |
| **Component Protection** | **Nej** | Kräver online |
| **SFD/SFD2** | **Nej** | Gäller MQB Evo/MEB, inte din bil |
| **PMI (komponentinitialisering)** | **Nej för VAG** | Ford/Lincoln/Mazda |
| **VAG Guidance** | **Ja, om aktiv i din region** | Omfattning per modul är det du testar |

---

## 4. Testprotokoll: kartlägg verktyget på din bil på 45 minuter

Det här är det ärliga svaret på "vad kan jag göra" — **kör det själv och skriv ned utfallet**.
Ordningen är vald så att du bara läser i början och kodar sist.

**Förberedelse:** laddare på batteriet, kabel (inte Wi-Fi), AutoScan körd och exporterad.

| # | Test | Så här | Förväntat | Skriv ned |
|---|---|---|---|---|
| 1 | **Alla moduler svarar** | AutoScan | Nästan alla gröna; 02/53 saknas (manuell låda, manuell broms) | Antal moduler |
| 2 | **ECU-info** | Motor → ECU Information | Delnummer **04L906…**, SW-version, VIN | Delnr + SW |
| 3 | **Live-data djup** | Motor → Live Data → lista | Ser du **EGT, laddtryck, IAT, oljetemp, rail pressure**? | Vilka finns |
| 4 | **Freeze frame** | Motor → felkoder → freeze frame (om kod finns) | Varvtal/last/temp vid felet | Fungerar? |
| 5 | **Actuation test** | Motor → Actuation Test | Kylfläkt, EGR, turboaktuator, bränslepump går att tvinga | Vilka |
| 6 | **Adapteringskanaler** ⚠️ **viktigast** | 17 Instrument eller 09 → Adaptation | Visas **kanalnummer** (gammal stil) eller bara namngivna UDS-poster? | Kanaler? |
| 7 | **Lång kodning** | 09 → Coding | Ser du byte/bit, eller bara färdiga val? | Editor-typ |
| 8 | **Styrda funktioner** | VW-meny → "Guided" / "VAG Guidance" | Finns flöden för din bil? | Ja/nej |
| 9 | **SAS-kalibrering** | Service → SAS | Kräver kod? Slutförs? | Utfall |
| 10 | **ABS-luftning** | Service → ABS Bleeding (kod `40168`) | Sekvensen startar och går igenom per hjul | Utfall |
| 11 | **Start/stopp-reset** | Service → Start/Stop | Hittar den modul 61/19? | Utfall |
| 12 | **Kodning + återställning** | Koda en **ofarlig** post, t.ex. bältespling av → sedan tillbaka | Accepteras, och går att återställa | Ja/nej |

**Tolkning:** klarar du test 6 och 7 har du ett verktyg som i praktiken kan ersätta VCDS för
kodning på din bil. Klarar du bara 1–5 är D8W en **utmärkt läsare** och du behöver VCDS för
kodningen. Båda utfallen är legitima — men bara det ena gör att du kan lämna VCDS hemma.

---

## 5. Modul-för-modul: vad som är värt att gräva i på din bil

| Modul | Vad D8W kan göra som är värt något | Risk |
|---|---|---|
| **01 Motor (EDC17C64)** | Live-data (EGT/ladd/rail), aktiveringstester, felkoder, adaptionsreset, spridarkod-kontroll | Låg vid läsning, medel vid kodning |
| **03 ABS/ESP (9.0i)** | Koda bort ESP, **ABS-luftning**, SAS-kalibrering, bromsassistans-nivå, XDS om den erbjuds | **Medel–hög** — fota originalkoden |
| **09 Centralelektrik (BCM)** | Belysning, komfort, DRL, TPMS i installationslistan. Här sitter dessutom den **virtuella gatewayn** | Medel: felkodad BCM = mycket strul |
| **17 Instrument** | Serviceintervall, oljetemp i MFA (om tillåtet), enheter | Låg |
| **19 Gateway** | Installationslista — vilka moduler bilen *tror* finns. **Börja här när något är konstigt** | Låg vid läsning |
| **44 Servostyrning** | Adaption av servo-karakteristik (om erbjuds) | Låg |
| **61 Batterireglering** | Batteriregistrering, start/stopp-beteende | Låg |
| **08 Klimat** | Fläkt-/kompressortester, spjällkalibrering | Låg — men **ta bort AC:n fysiskt** för bankörning, det ger mer |
| **5F Infotainment** | Kodning, enheter, backkamera | Låg |
| **42/52 Dörrar** | Fönsterinitialisering, lås | Låg |

---

## 6. Det D8W inte ger dig — ens med tur

| Saknas | Varför det spelar roll |
|---|---|
| **VCDS "measuring blocks" med 10 fält samtidigt** | D8W:s live-data är graf/lista — VCDS visar fler fält per grupp och med label-filer |
| **Label-filer / balloon-help** | VCDS berättar vad byte 6 bit 3 *betyder*. D8W visar ofta bara värdet |
| **Kanaladaption på äldre vis** | PQ25 är kanalbaserad; om D8W är UDS-centrerad tappar du de kanalerna (test 6) |
| **Output-test-sekvenser som i VCDS** | VCDS kan köra sekvenser per modul; D8W har enskilda actuation tests |
| **Mappning/flash** | Aldrig — det är PCMFlash/KESS3 |
| **Immo/nyckel/komponent­skydd** | Aldrig — ODIS + GeKo |

---

## 7. Arbetsfördelning: vilket verktyg gör vad

| Uppgift | Bästa verktyget |
|---|---|
| Snabb felsökning på okänd bil (alla märken), topologi, kunders bilar | **D8W** |
| Fördjupad VAG-diagnos, mätblock, kanaladaption, label-hjälp | **VCDS** |
| Koda bort ESP, hill hold, TPMS på din bil | D8W **eller** VCDS — testa vilket som når kanalerna |
| ABS-luftning efter bromsbygge | D8W (kod `40168`) eller VCDS |
| Logga EGT/laddtryck per pass | D8W (låg frekvens) eller egen CAN-logg ([can-id-lasning.md](can-id-lasning.md)) |
| Effekt, vrid, DPF/EGR/AdBlue | **Mappare** (PCMFlash/KESS3) |
| Nyckel, immo, komponentskydd | **ODIS + GeKo** |
| Bygglogg och klassdokumentation | **D8W Pre/Post-Scan PDF** |

---

## 8. Källor

- **XTOOL D8 User Manual v6.9** (xtooltech.com, PDF) — specialfunktionernas kapitelindelning
  (ABS Bleeding, Oil Reset, EPB, SAS, BMS Reset, Injector Coding, DPF Regeneration, TPMS
  Reset), rapport/replay/filhanterare, varningar om spänning och DLC
- **XTOOL officiell D8W-sida** — funktionslista, "VAG Guidance … suspended in the US",
  `Online Programming: N`
- **Albionshire Car Diagnostics**, "VAG Guided Functions Explained" — vad styrda funktioner är
  (moduladaptioner, priming/luftning, kalibrering av styrvinkel/gasspjäll/EGR/turboaktuator)
  **och brasklappen** att långt ifrån alla "VAG-kompatibla" verktyg har fullt stöd
- **OBD4, "The Best Diagnostic Tools & Software for VAG Cars (2026)"** — vad "full
  modulåtkomst" innebär och varför multi-brand-verktyg har varierande VAG-djup
- **TDIClub-forum** — användarrapport att XTool läser VAG-specifika värden (t.ex. DSG-temp)
- **polo.blue / PQ25-dokumentation** — virtuell gateway i BCM, kanalbaserad adaptation

*Verktygets djup per modul är det enda som betyder något, och det står ingenstans i
annonserna. Test 6 i § 4 är hela svaret på din fråga — kör den först.*
