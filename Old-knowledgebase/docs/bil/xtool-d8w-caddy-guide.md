# XTOOL D8W + Caddy 2018 (2.0 TDI DFSF) — komplett bruksanvisning

> Skriven 2026-11-29 för **din** bil: Caddy IV (PQ25), EDC17C64, manuell 5-växlad, banbil.
> Bygger på XTOOL:s dokumenterade funktionslista och VAG:s diagnosuppbyggnad — **menynamn
> varierar mellan mjukvaruversioner**, så ⚠️ markerar steg där du ska läsa på skärmen i
> stället för att lita på mitt ord.
>
> Läs tillsammans med: [caddy-obd-moduler.md](caddy-obd-moduler.md) (adresser och CAN-ID:n),
> [vw-obd-ecu-flash.md](vw-obd-ecu-flash.md) (mappning — D8W gör inte det),
> [caddy-bana-optimering.md](caddy-bana-optimering.md) (vad du vill koda bort).

---

## 0. Vad D8W kan och inte kan på den här bilen

| Kan | Kan inte |
|---|---|
| Full systemdiagnos på alla PQ25-moduler | Flascha/omprogrammera ECU-mjukvara (`Online Programming: N`) |
| Topologikarta över modulnätet | Nyckel-/immoarbete (kräver ODIS + GeKo) |
| Live-data och loggning till CSV | Ersätta VCDS fördjupning i PQ25:s kanaladaptioner |
| 42+ servicefunktioner (DPF, AdBlue, ABS, start/stopp …) | Komponent­skydd (Component Protection) på VAG — kräver online |
| ECU-kodning / "hidden functions" för VW/Audi/Skoda | PMI på VAG (PMI är Ford/Lincoln/Mazda) |

Kort: **D8W ersätter din verkstads diagnosdator, inte din mappare och inte ODIS.**

---

## 1. Innan första start

1. **Ladda plattan fullt** (Type-C PD). Gör aldrig en längre operation på halvt batteri.
2. **Skaffa Wi-Fi** — uppdateringar och AI-funktioner kräver nät. Verkstadsnät eller mobil
   hotspot fungerar.
3. **Registrera enheten** vid första start (XTOOL-konto + serienummer). Utan registrering får
   du inga uppdateringar, och 3-årsperioden räknas från aktiveringen.
4. **Kontrollera versionen** direkt: inställningar → om → mjukvaruversion. "V2.0/2026" ska stå.
5. **Uppdatera allt** innan du går ut till bilen: fordonsmjukvara för VW + VCI-boxens firmware.
   En halvfärdig fordonsuppdatering är den vanligaste orsaken till "modulen svarar inte".

> **Ett tips som sparar tid:** gör uppdateringarna hemma. I bilen vill du inte vänta 20 minuter
> på ett nedladdat paket med tändningen på.

---

## 2. Koppla in

| Steg | Gör så här |
|---|---|
| 1 | Hitta OBD-uttaget: under instrumentbrädan på förarsidan, ovanför pedalerna på Caddy |
| 2 | Sätt **VCI-boxen** i OBD-uttaget — den ska klicka i |
| 3 | **Tändning på** (nyckeln till läge 2 / startknapp utan broms). Motor **av** om inget annat sägs |
| 4 | Starta **D8W-appen** → välj VCI-enheten. Wi-Fi-parningen sker en gång per box |
| 5 | Vänta tills **grön anslutningsindikator** innan du går vidare |

**Räckvidd:** upp till ~20 m (66 ft) via Wi-Fi — du kan stå vid motorrummet och köra
dubbelriktade tester. Men:

- **Gör aldrig kodning på avstånd.** Sitter kabeln i och du står bredvid bilen har du kontroll
  över vad som händer om något går fel.
- Vid **långa operationer** (DPF-regenerering, ABS-luftning): anslut **kabeln** i stället.
  D8S-argumentet gäller även D8W — tråd är stabilare.

**Ström:** sätt en **laddare på batteriet** inför allt som tar mer än fem minuter. På en banbil
som står mycket är batteriet ofta halvladdat, och ett spänningsfall mitt i en kodning är det
som kostar pengar.

---

## 3. Välj bil — rätt sätt

1. Välj **Diagnostics** → **Europe** → **Volkswagen**.
2. Låt verktyget läsa **Auto VIN** först. Det ger dig VIN och oftast rätt årsmodell/motor.
3. Kontrollera att det står **Caddy (2K) / 2018 / 2.0 TDI** ⚠️. Stämmer inte Auto VIN, välj
   manuellt — fel bil = fel servicefunktioner i menyn, ibland med spärrar som följd.
4. **Skriv upp** vilken bilprofil du valde. Nästa gång går det på tio sekunder.

**Första gången:** gör en **AutoScan (all systems)** innan du rör något. Den sparar bilens
utgångsläge — din baslinje. Exportera rapporten (§ 9).

---

## 4. Topologikartan — D8W:s starkaste kort på just din bil

PQ25 har en **virtuell gateway inbyggd i BCM:en (J519)**. Det gör att en modul som tappat
kommunikationen inte alltid syns som en tydlig felkod — men den syns **i topologin**.

Så läser du den:

- **Grön** nod = kommunicerar. **Röd/grå** = svarar inte eller är inte kodad som installerad.
- Klicka på en nod → modulens felkoder och live-data.
- Ett **rött löv** medan resten är grönt = den modulen (kabel, säkring, jord) — inte nätet.
- **Flera röda i samma gren** = bussen eller en gemensam matning/jord.

Använd det här före du börjar mäta kablar. Det är tio sekunder mot trettio minuters
multimeterarbete.

⚠️ Vissa versioner visar topologin som en separat flik ("Topology"), andra som en del av
systemscanningen.

---

## 5. Läsa felkoder — och tolka dem rätt

| Kodtyp | Betyder | Gör |
|---|---|---|
| **P0xxx** | Motorn/drivlina | Börja här om bilen går dåligt |
| **U0xxx** | Kommunikation mellan moduler | Nästan alltid gateway-/bussproblem — kolla topologin först |
| **B/C-koder** | Kaross / chassi | Ofta glapp i dörr eller säkring |
| **Statusbyte** | `aktiv/statisk`, `sporadisk`, `ej testad` | **Sporadisk** = har hänt, händer inte nu. Rensa och se om den kommer tillbaka |

Läsordning som fungerar:

1. **AutoScan** → alla koder, alla moduler.
2. **Freeze frame** på motorkoden: varvtal, last, temperatur vid tillfället. Det berättar *när*
   felet hände, vilket är halva diagnosen.
3. **Live-data** på misstänkt givare innan du byter något.
4. **Rensa** → kör → läs igen. En kod som kommer tillbaka direkt är verklig; en som kommer
   efter en vecka är sporadisk.

---

## 6. Live-data och loggning (det du behöver på bana)

D8W klarar **8-i-1 graf med uppspelning och CSV-export**.

**Så loggar du ett pass:**

1. Motor → **Live Data** → välj värden (börja med 8, fler sänker uppdateringsfrekvensen).
2. Starta loggning **innan** du rullar ut, stoppa efter passet.
3. Exportera **CSV** → öppna i Numbers/Excel/python.

**Vad du ska logga på din bil** (kopplar till [caddy-bana-optimering.md](caddy-bana-optimering.md)):

| Prioritet | Värde |
|---|---|
| 1 | **EGT** (alla tillgängliga sensorer) |
| 2 | **Laddtryck** mål vs faktiskt |
| 3 | **IAT** (insugstemperatur) |
| 4 | **Oljetemperatur** |
| 5 | Bränsletryck / rail pressure |
| 6 | Insprutningsmängd |
| 7 | Kylvätsketemp |
| 8 | Lambda (om tillgänglig) |

⚠️ D8W:s loggning är **långsam jämfört med en dedikerad logger** (några Hz, inte 100 Hz). För
att hitta ett spik i EGT vid en viss kurva räcker den inte — men för att se trender över ett
pass duger den gott. Vill du hög frekvens: se [can-id-lasning.md](can-id-lasning.md).

---

## 7. Servicefunktionerna som passar din bil

Menysökväg: **Special Functions / Service** → välj funktion. ⚠️ Namnen varierar.

| Funktion | När | Förkrav | Risk |
|---|---|---|---|
| **DPF Regeneration** | Efter mycket kortkörning; kontrollera sotmassa | Parkerad, varm motor, tillräckligt med bränsle, inga aktiva felkoder | **Hög värme** — gör utomhus, aldrig i garage. **På din bil är DPF borta** (se egr-dpf-adblue-bana.md) → funktionen är då ointressant |
| **AdBlue / SCR Reset** | Efter påfyllning eller om nivåfelet hänger kvar | Tändning på | Låg. Din bil har SCR — relevant om systemet sitter kvar |
| **Start/Stop Reset** | Efter batteribyte eller om S/S beter sig | Tändning på | Låg |
| **EGR Relearn / VGT Relearn** | Efter rengöring eller byte av EGR/ turbo | Motor på tomgång | Medel — bilen kan gå orent under inlärningen |
| **ABS Bleeding** | Efter bromsvätskebyte eller bromsarbete | **Kräver inloggning** (VAG:s standardkod för grundinställningar är dokumenterad, t.ex. `40168`) och laddare på batteriet | Medel. Gör aldrig detta med luft i systemet kvar |
| **Steering Angle (SAS) Calibration** | Efter hjulinställning eller rattbyte | Kör rakt fram en kort bit först | Låg |
| **Throttle Relearn** | Efter rengöring av spjällhus | Tändning på, motor av | Låg |
| **Injector Coding** | Efter spridarbyte | Spridarens kod på spridaren | **Hög** — fel kod = fel bränslemängd |
| **Service/Oil Reset** | Serviceintervall | — | Ingen |
| **Transport Mode (av)** | Om bilen råkat hamna i transportläge | — | Låg |
| **Battery Registration** | Efter batteribyte (start/stopp-system) | Kräver att du anger rätt batterityp | Låg, men **fel kodning stänger av start/stopp** |

**Om inloggningskoder:** vissa servicefunktioner frågar efter en kod. VAG:s
*service*-koder är dokumenterade i verkstadslitteraturen och är inte samma sak som
immo/SKC — de senare ska du inte försöka ta fram själv (se
[security-codes-identifiera.md](security-codes-identifiera.md)). Hittar du inte koden: gör
funktionen i VCDS i stället, eller låt en verkstad göra den.

---

## 8. ECU-kodning / "hidden functions" — säkert arbetssätt

D8W kan koda VW/Audi/Skoda: online- och offline-kodning, komponentmatchning, adaptionsreset
och att slå på/av funktioner.

**Arbetsregler (de här är inte förhandlingsbara):**

1. **Läs och spara originalkoden först.** Skärmdump eller foto av skärmen — varje modul, varje
   byte som ändras.
2. **En ändring i taget.** Koda → bekräfta → kontrollera → nästa.
3. **Skriv ned vad du gjorde** i en loggbok (datum, modul, gammalt värde, nytt värde). På en
   banbil är det här din kvittens mot klassregler och mot din egen glömska.
4. **Laddare på batteriet.**
5. **Koda aldrig på Wi-Fi på avstånd.** Kabel + bredvid bilen.

**Det du realistiskt vill koda på din bil** (från optimeringsguiden): start/stopp av,
ASR/ESP, hill hold av, TPMS av, bältespling av, DRL/komfortfunktioner av.

⚠️ PQ25 är **kanalbaserad** på äldre vis. D8W gör jobbet via sitt VAG-gränssnitt, men om du
hittar en inställning som inte finns i D8W:s meny är **VCDS** fortfarande det verktyg som
kommer åt kanalerna. Räkna med att ha båda om du ska koda mycket.

---

## 9. Rapporter — använd dem på riktigt

D8W gör **Pre/Post-Scan Report**. Det är inte bara verkstadsdokumentation:

- **Före/efter bankörning:** spara en före-scan när bilen är frisk. Nästa gång något händer har
  du en referens.
- **För klassbesiktning:** en före/efter-rapport med VIN, datum och felkoder visar att bilen
  var frisk när den byggdes om.
- **För dig själv:** PDF:erna blir din servicehistorik på en bil som inte längre har en
  servicebok som stämmer.

Exportera till PDF och lägg dem i samma mapp som byggdokumentationen.

---

## 10. När det inte fungerar

| Symptom | Orsak / åtgärd |
|---|---|
| "No communication" | Tändning av, VCI inte parad, säkring till OBD-uttaget, eller gateway vägrar |
| Fungerar på motor men inte på andra moduler | Normalt på en del bilar med tändning i fel läge — slå på tändningen helt |
| "Function not supported" | Bilprofilen är fel, eller modulen saknar funktionen (PQ25 har t.ex. ingen elektrisk parkeringsbroms) |
| Kodning "accepted" men inget händer | Vissa funktioner kräver att modulen går i viloläge — slå av tändningen 30 s och läs igen |
| VAG Guidance saknas | Funktionen har varit **avstängd i USA** enligt XTOOL:s egen sida — kontrollera att den är aktiv i din region |
| Uppdatering fastnar | Wi-Fi, lagringsutrymme, eller att en fordonsuppdatering påbörjats halvvägs — starta om och gör om |
| Verktyget "glömmer" bilen | Normalt; bilprofilen ligger kvar men VIN måste läsas om |

---

## 11. Arbetsflöde för din banbil — så använder du den i praktiken

```
FÖRE SÄSONGEN
1. AutoScan + spara PDF  (baslinje på frisk bil)
2. Servicefunktioner: nollställ service, kontrollera start/stopp
3. Kodning: ESP/ASR, hill hold, TPMS, pling  (en ändring i taget, logga allt)
4. AutoScan igen + spara PDF  (efterbild)

VARJE BANHELG
5. Live-data-logg per pass → CSV → EGT/laddtryck/IAT/oljetemp
6. Efter helgen: läs felkoder, spara Post-Scan

NÄR NÅGOT GÅR SÖNDER
7. Topologikarta först → röd nod = den modulen
8. Freeze frame → när hände det
9. Live-data på givaren → mät innan du byter
```

---

## 12. Checklista före varje kodning

- [ ] Fulladdad platta, laddare på bilbatteriet
- [ ] Kabel, inte Wi-Fi
- [ ] Originalkod fotograferad
- [ ] En ändring i taget
- [ ] Loggbok uppdaterad
- [ ] AutoScan före och efter
- [ ] Förstår du inte en post i menyn — rör den inte

---

## 13. Vad du kan ändra för prestanda — och var

**Ärlig sammanfattning först:** kodning ger nästan ingen effekt. Det som ger varvtid via
verktyget är att **bilen slutar strypa sig själv** (ESP/ASR, hill hold, momentbegränsning) och
att du **får se temperaturerna**. Effekt och vrid sitter i mappen, inte i menyerna.

Kolumnen "Var" anger moduladress — se [caddy-obd-moduler.md](caddy-obd-moduler.md) — och
motsvarande meny i D8W (⚠️ namn varierar).

### A. Saker som faktiskt gör bilen snabbare/körbarare

| Vad | Var | Vad det ger | Risk | Återställbart |
|---|---|---|---|---|
| **ESP av** (koda till variant utan ESP) | **03 ABS** → ECU Coding / long coding | Bilen slutar bromsa enskilda hjul mitt i kurvan. **Största körbarhetsvinsten i hela listan** | Medel — spara originalkoden. En del moduler slår på ESP igen över ~50–70 km/h: testa | Ja, koda tillbaka |
| **ASR av** | Rattknappen (inget att koda) — ett tryck | Hjulen får spinna ur kurva | Låg | Tryck igen |
| **XDS / elektronisk differentialspärr** — om modulen erbjuder | **03 ABS** → Adaptation ("XDS" / "EDS") ⚠️ | Bromsar innerhjulet mjukt = bättre utgång ur kurva. **Nästan som en billig diffbroms** | Låg–medel; sliter belägg | Ja |
| **Hill hold av** | **03 ABS** → Coding byte 16 bit 0 (eller Adaptation) | Ingen fasthållning som bråkar vid start/stopp i depå | Låg | Ja |
| **Bromsassistans** (svag/medium/stark) | **03 ABS** → Adaptation, kanal för "Brake Assist" ⚠️ | Pedalkänsla: hårdare/mjukare angrepp vid hård inbromsning | Låg | Ja |
| **Styrväxelns karakteristik** (om erbjuds) | **44 Servostyrning** → Adaptation ⚠️ | Tyngre/mer konsekvent servo på bana | Låg | Ja |
| **Oljetemperatur i MFA** (om klustret tillåter) | **17 Instrument** → Adaptation ⚠️ | Du ser oljetempen i färddatorn i stället för att gissa | Ingen | Ja |
| **Start/Stop av** | **19 Gateway / 61 Batterireglering** → Adaptation (spänningsgräns) | Motorn dör inte vid rödflagg eller depåstopp | Ingen | Ja |
| **TPMS av** | CAN-installationslistan (kanal 61 / gateway) | Ingen varning med racehjul | Ingen | Ja |
| **DRL, komfortblink, cornering light av** | **09 Centralelektrik** → Coding | Några ampere till generatorn, mindre distraktion | Ingen | Ja |

### B. Servicefunktioner som ger tillbaka effekt du tappat

| Vad | Var | Varför det märks |
|---|---|---|
| **DPF-regenerering** (om filtret sitter kvar) | Service → DPF Regeneration | Ett fullt filter = mottryck = effektförlust. **På din bil ska filtret ändå bort** — se [egr-dpf-adblue-bana.md](egr-dpf-adblue-bana.md) |
| **Adaptionsreset** efter insugsrengöring/EGR-arbete | Motor → Adaptation / Reset | Bilen slutar köra på gamla inlärda värden |
| **EGR-/VGT-relearn** | Service → EGR / VGT Relearn | Turbon och EGR-ventilen hittar sina ändlägen igen |
| **Spridarkodning** (kontroll, inte ändring) | Service → Injector Coding | Fel kod sedan tidigare byte = fel bränslemängd. Kontrollera att koden stämmer med spridaren |
| **Gasspjällsinlärning** | Service → Throttle Relearn | Jämnare tomgång, korrekt pedalrespons |
| **Styrvinkelkalibrering** efter hjulinställning | Service → SAS Calibration | ESP/ABS räknar rätt — viktigt när du ändrat camber |

### C. Det här **låter** som prestanda men kräver mappning — inte verktyget

| Vad | Varför D8W inte kan | Var det görs |
|---|---|---|
| **Effekt och vrid** | Ingen flashfunktion (`Online Programming: N`) | PCMFlash / KESS3 (se [vw-obd-ecu-flash.md](vw-obd-ecu-flash.md)) |
| **Momentbegränsare 1:an/2:an** | Ligger i kalibreringen | Mappen |
| **Varvstopp / toppfartsbegränsare** | Kalibrering | Mappen |
| **Pedalkarakteristik (gasrespons)** | Pedalkurvan är en map, inte en kodning. "Throttle relearn" återställer bara inlärningen | Mappen |
| **Laddtryck, insprutning, EGT-modell** | Kalibrering | Mappen |
| **EGR/DPF/AdBlue bort** | Både hårdvara och kalibrering | Verkstad + mappare |

### D. Det som ger mest — utanför verktyget

Verktyget hjälper dig **mäta och låsa upp**, men varvtiden sitter här (detaljer i
[caddy-bana-optimering.md](caddy-bana-optimering.md)):

1. **Vikt** (1 450 → 1 150 kg är mer än någon kodning någonsin ger)
2. **Diffbroms** (Quaife QDF26R för 02S/02R — om modulen inte har XDS är detta nästa steg)
3. **Bromsar som håller ett pass** (belägg + vätska + kylning)
4. **Däck och camber**
5. **Coilover + bladfjäder bak**
6. **Kylning** (IC, oljekylare, kanaler)

### Rekommenderad ordning med verktyget i hand

```
1. AutoScan + PDF             (baslinje)
2. Spara originalkoder         (foto på varje modul du ska röra)
3. Koda bort ESP/ASR           ← störst effekt av allt i den här filen
4. Hill hold + TPMS + pling    (komfort/renstädning)
5. Start/Stop av
6. XDS/bromsassistans om modulen erbjuder det
7. Oljetemp i MFA              (för att kunna logga på bana)
8. AutoScan + PDF              (efterbild, spara till byggloggen)
```

**Och en varning som hör hit:** allt i tabell A är kodning i säkerhetssystem. Gör en ändring i
taget, spara originalkoden, och testa på en säker yta innan du litar på det på banan. En
ABS-modul med fel kod går i limp — och då är det inte bara ESP:en du tappar.

## 14. Källor och förbehåll

- **XTOOL officiell produktsida** (D8W) — funktionslista: full systemdiagnos, topology
  mapping, 4 000+ aktiva tester, ECU-kodning, PMI, ADAS, 42+ servicefunktioner, 8-i-1
  live-data med CSV, "Online Programming: N", "VAG Guidance … suspended in the US"
- XTOOL:s **uppdateringssida** — 3 år gratis, därefter prenumeration
- **xtoolshop.eu** (D8S vs D8W) — hårdvaruspecifikation, användningsfall för trådlöst vs kabel
- **polo.blue** / PQ25-dokumentation — gatewayn virtuell i BCM (J519), kanalbaserad adaptation
- **ISO 14229 / VAG:s adressindelning** — modulstruktur, se
  [caddy-obd-moduler.md](caddy-obd-moduler.md)
- Ross-Tech/VCDS-litteratur — serviceinloggningar och grundinställningar på VAG

**Förbehåll:** menynamn, exakta steg och vilka funktioner som är upplåsta beror på
mjukvaruversion, region (EU/Global) och bilprofil. Läs på skärmen — det här är kartan, inte
facit. Och på en banbil: **spara alltid originalkoden innan du ändrar en enda byte.**
