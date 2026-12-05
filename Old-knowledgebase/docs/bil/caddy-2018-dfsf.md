# VW Caddy 2018 — 2.0 TDI DFSF, 5-växlad, banbil (amatörklass)

> Sammanställt 2026-11-29. Bilen: Caddy IV, 2.0 TDI **DFSF** (75 PS), 5-växlad manuell,
> årsmodell 2018, används som racingbil i amatörklass.
>
> **Läs så här:** uppgifter märkta ✅ är belagda i flera oberoende källor. Uppgifter märkta
> ⚠️ är rimliga men **måste** verifieras på din bil (PR-koder, VCDS, delnummer på
> styrdonet) — VW ändrar detaljer mitt i en årsmodell, och just 75 PS-varianten är
> ovanlig nog att delkataloger blandar ihop den med 102/122 PS.

---

## 1. Identifiera bilen exakt

| | |
|---|---|
| Generation | **Caddy IV** (typ 2K, ansiktslyftning 2015) ✅ |
| Årsmodeller | 2015–2020 (ersattes av Caddy V på MQB 2020/21) ✅ |
| Karosserikoder | **SAA/SAH** = skåpbil (Van) · **SAB/SAJ** = Kombi/Life ✅ |
| Plattform | **PQ25** (A05), inte MQB ✅ |
| Motorkod | **DFSF** — 2.0 TDI, **EA288** ✅ |

**Gör detta först:** slå upp bilens **PR-koder** (klistermärket i serviceboken/reservhjulsbrunnen
eller via VIN hos ÅF). De sex sista tecknen i VIN:et plus PR-listorna ger dig exakt vilka
bromsar, fjädrar, växellåda och styrdon bilen byggdes med. Utan dem gissar alla delkataloger.

---

## 2. Mått och vikter

| Mått | Värde |
|---|---|
| Längd | 4 405–4 500 mm (Maxi 4 875–4 878 mm) ✅ |
| Bredd | 1 793 mm (speglar tillkommer) ✅ |
| Höjd | 1 798–1 836 mm beroende på utförande ✅ |
| Axelavstånd | ~2 680 mm (Maxi ~3 006 mm) ⚠️ |
| Tjänstevikt | ca 1 400–1 600 kg beroende på utrustning ⚠️ |
| Tank | 50 l ✅ |
| Hjulbas för spårvidd | 5×112 PCD, navhål 57,1 mm ✅ |

Låg vikt är Caddyns enda riktiga fördel på bana: den är byggd som transportfordon, inte som
sportbil, men det finns mycket att plocka bort.

---

## 3. Motor — EA288, kod DFSF

| | |
|---|---|
| Familj | **EA288** (efter EA189) ✅ |
| Slagvolym | 1 968 cm³, 4 cyl, 16 v, DOHC ✅ |
| Borrning/slag | 81,0 × 95,5 mm ✅ |
| Kompression | 16,2:1 ✅ |
| Effekt | **75 PS (55 kW) @ 2 400–4 500 rpm** ✅ |
| Vridmoment | **225 Nm @ 1 200–2 300 rpm** ✅ |
| Bränslesystem | Common rail, Bosch ✅ |
| Turbo | VTG (variabel geometri), luftkyld laddluftkylare ✅ |
| Emissionsklass | Euro 6, **DPF** + **SCR/AdBlue 9 l** ✅ (enligt VW:s Caddy-broschyr har även 75 PS AdBlue) |
| **Styrdon** | **Bosch EDC17C64**, VW-delnr **04L906016GJ** ⚠️ |
| Kamdrivning | **Tandrem** (interference-motor) ✅ |
| Oljepump | **Drivs av en nedsänkt rem inuti vevhuset** — EA288:s signum ✅ |
| Olja | VW 507.00, ca 5,5 l med filter ⚠️ |

### EA288:s tekniska egenheter som spelar roll

- **Oljepumpsremmen** ligger i olja. Den byts inte enligt alla servicescheman men är en känd
  haveripunkt — frågar du en motorrenoverare är det första de nämner.
- **Tandremmen** driver kamaxlarna; motorn är interference, så ett rembrott = ventilsallad.
- **Termostathus/vattenpump i plast** är en återkommande läcka på EA288.
- **EGR-kylaren** (där den finns kvar) är en annan känd punkt.
- **DPF** kräver varmkörning; bilen är byggd för distribution, inte för 3-minuterspass.

---

## 4. Drivlina — det verkliga taket

| | |
|---|---|
| Växellåda | **5-växlad manuell**, MQ250-familjen (**0A4**/02R/02S) ✅ |
| Konstruktionstak | **250 Nm** ✅ |
| Oljemängd | 1,7 l (0A4), VW **G 052 512 A2** ✅ |
| Serviceintervall låda | ~80 000 km ⚠️ |
| Koppling | Enkelmassesvänghjul? **Nej — dubbelmassesvänghjul (DMF)** ⚠️ kontrollera |
| Drivning | Framhjulsdrift ✅ |

**Nyckeltal:** bilen lämnar fabriken med **225 Nm** i en låda specad för **250 Nm**. Du har
alltså 25 Nm marginal i hela drivlinan. En typisk "stage 1" på en 2.0 TDI landar på
**300–340 Nm**, vilket är över taket. Kopplingen och DMF får ta smällen, och på bana
(upprepade växlingar under full last, höga temperaturer) ger den upp först.

Tre realistiska vägar:

1. **280–300 Nm toppvrid + uppgraderad koppling.** Billigast, håller för amatörklass.
2. **Effekt uppåt i varvtal i stället för vrid.** Diesel ger effekt = vrid × varv. Flyttar du
   bränslet uppåt får du register utan att slå sönder lådan — men **EGT stiger**, och det är
   nästa gräns (liten VTG-turbo under ihållande last).
3. **6-växlad MQ350 (02Q), specad 350 Nm.** Rätt väg om du vill åt 340 Nm — men det är ett
   bygge (låda, drivaxlar, koppling, fästen, kodning), inte en mapp.

75 PS-varianten kan ha **mindre turbo och andra spridare** än 102/122 PS ⚠️ — verifiera
delnummer innan du jagtar deras siffror.

---

## 5. Chassi, bromsar, hjul

| | |
|---|---|
| Framvagn | MacPherson med undre bärarm ✅ |
| Bakvagn | **Stel bakaxel med bladfjädrar** (Caddy IV, varianter) ⚠️ — Caddy V (2020+) bytte till coil/MQB |
| Frambroms | **288 × 25 mm** ventilerad ✅ |
| Bakbroms | **272 × 10 mm** solid ✅ |
| Hjul | 6J×15 eller 6J×16, **5×112**, navhål 57,1 ✅ |
| Däck original | 195/65 R 15 eller 205/55 R 16 ✅ |
| Styrning | Elektrisk servo ✅ |

Bromsarna är bilens svagaste punkt för bankörning: 288 mm framskiva på ~1 500 kg med
transportbelägg räcker till två hårda varv, inte till ett pass. **Ingen mappning kompenserar
fade.**

---

## 6. Styrdon och flashning

Se [vw-obd-ecu-flash.md](vw-obd-ecu-flash.md) för hela verktygsöversikten. Kortversionen för
just den här bilen:

| | |
|---|---|
| Styrdon | Bosch **EDC17C64** ⚠️ |
| OBD-flash | **Ja**, med TPROT-medvetet verktyg |
| Billigaste legitima väg | **Tactrix OpenPort 2.0 + PCMFlash Module 50** (modulen täcker EDC17C64 via OBD, OBD-vr och bench) |
| Proffsväg | Alientech KESS3 / Autotuner (unlock + VR inbyggt) |
| Backup | Gör en **full läsning** (bench om du kan) innan första skrivningen |
| Checksummor | Verktyget fixar; annars WinOLS |

---

## 7. Kända fel att gå igenom innan bankörning

**EA288 (motor):**

| Punkt | Vad som händer | Åtgärd |
|---|---|---|
| Oljepumpsrem | Slits i oljan → oljetrycksfall → haveri | Byt förebyggande vid ~150–200 000 km |
| Vattenpump/termostathus | Plast som spricker, söt lukt, temp pendlar | Byt med kamrem |
| EGR-kylare | Läckage, kylvätskeförlust, vit rök | Bort i filen; plugga kretsen korrekt |
| DPF | Täpps av kortkörning, regenerering mitt i pass = effektbortfall | Bort i filen (lagligt för banbil) |
| Insprutare/sätesläckage | Kallstart, sot i oljan, "dieselknack" | Läckagetest |
| Insugssot/spjäll | Effektbortfall, ojämn gång | Rengöring |

**Caddy (kaross):**

- **Bladfjädrar bak** som sätter sig → bilen hänger bak, dålig viktfördelning.
- **Bussningar i bakaxeln** — glapp känns som "vandrande" bakvagn i snabba partier.
- **Skjutdörr** (Kombi/Life): spår, rullar, lås — skramlar och kan gå upp.
- **Rost vid tröskel/hjulhus** på bilar som gått i salt.
- **Elservo/hjulvinkelgivare** ger udda felkoder efter stora hjulgeometriändringar.

---

## 8. Service — rimligt schema att utgå från

| Post | Intervall | Not |
|---|---|---|
| Motorolja + filter | 15 000 km / 1 år | VW 507.00 |
| Bränslefilter | ~60 000 km | Viktigt på CR |
| Luftfilter | 30–60 000 km | Byt oftare på bana (damm) |
| Kupefilter | 1 år | — |
| Växellådsolja | ~80 000 km | 1,7 l G 052 512 A2 |
| Kamrem + vattenpump | **210 000 km / 8 år** ⚠️ verifiera i din servicebok | Interference-motor |
| Bromsvätska | 2 år (1 år på bana) | DOT 4 / race-vätska |
| DPF-aska | inspektion vid ~150 000 km | Bort i filen på din bil |

---

## 9. Banbygge — prioritetsordning

Ordningen är vald efter vad som faktiskt ger varvtid och vad som går sönder först.

**1. Säkerhet (klasskrav, görs först)**
Bur, bälte, brandsläckare, huvudströmbrytare, stol, ratt. Reglementet avgör — läs det innan
du köper något.

**2. Bromsar**
- Race-vätska (DOT 4, hög kokpunkt) + luftning.
- Belägg av banmodell (t.ex. Carbotech/Pagid/PFC-klass) — detta är den enskilt största
  förbättringen per krona.
- Kylda skivor fram (slitsade/borrade är kosmetika; **kylning via slang** är funktion).
- Vid behov: större frambroms från tyngre PQ25/MQB-bil med rätt okhållare — mät, bygg inte
  på antaganden.

**3. Hjul och däck**
- Lätta 15"/16"-fälgar, 5×112.
- Semi-slick i rätt bredd; Caddy är framtung och understyrd, så däcktryck och camber
  (kamvinkeljustering fram) gör mer än 20 hk.

**4. Fjädring**
- Coilover-kit finns från flera tillverkare för Caddy 2K (KW/ST, BC Racing, H&R m.fl.).
- **Bladfjädrarna bak** är begränsningen: antingen nya/omspända blad eller ett
  konverteringskit med spiralfjäder — det senare är ett ingrepp.
- Krängningshämmare fram + bussningar i bakvagnen.

**5. Kylning och vikt**
- Intercooler före mer laddtryck.
- Oljetempgivare/mätare — **obligatoriskt** att logga.
- Strippa: inredning, ljuddämpning, reservhjul, onödig el. Varje 50 kg märks.

**6. Motor och mapp (sist)**
- DPF/EGR bort (lagligt på din bil, sänker EGT och mottryck).
- Mapp med **EGT-begränsning kvar** och toppvrid inom lådans tak.
- Logga: IAT, EGT, oljetemp, bränsletryck, knackretard, laddtryck — per pass.

**Realistisk förväntan:** 130–150 hk och ~280–300 Nm är vad som är hållbart i den här bilen
utan att byta låda. Det räcker gott i amatörklass mot andra transportbilar — och bilen blir
inte snabbare av 340 Nm om kopplingen ger upp på varv tre.

---

## 10. Checklista att göra på din bil (innan du beställer något)

1. Läs **PR-koderna** och skriv ned dem.
2. Läs styrdonets **HW/SW-nummer** (VCDS: 01 Engine → Advanced ID / "Component"). Bekräfta
   EDC17C64 och delnumret — det avgör vilken PCMFlash-modul du behöver.
3. Kontrollera **turbo och spridare** (delnummer) för att veta om du har 75 PS-hårdvaran.
4. Mät **framskivans diameter och tjocklek** — 288×25 eller mindre/större.
5. Kontrollera **bakvagnen**: bladfjäder eller spiral? (Avgör fjädringsvägen.)
6. Läs ut och spara **hela ECU-filen** med VIN i filnamnet.
7. Kontrollera klassreglerna för **effekt/vikt** och **buller** (95–100 dB på de flesta banor).

---

## 11. Källor

- Volkswagen:s egen Caddy-broschyr (tekniska data 75/102/150 PS, 225/250/340 Nm) samt VW
  pressmaterial om bakaxelkonstruktion
- Wikipedia: Volkswagen Caddy (generationer, motorkoder, produktionsår)
- auto-data.net / ultimatespecs / vehiclespecs.io (mått, vikter, tjänstevikt)
- **SSP 820433 "The EA288 Diesel Engine Family"** (VW:s eget utbildningsmaterial: borrning,
  slag, kompression, EDC 17, kylvattenkyld laddluftkylare)
- powerupszczecin.pl, enginefinders.co.uk, thecarlane.com, carchecker.pro, europremiumparts.com
  (EA288-fel: oljepumpsrem, EGR-kylare, vattenpump, DPF, NOx-sensor)
- Brembo/Autodoc/Buycarparts-delkataloger för Caddy IV SAB/SAJ (288×25 fram, 272×10 bak,
  bladfjäder bak)
- gearboxlist.com / FCP Euro / Haynes (MQ250 5-vxl 250 Nm, 0A4 1,7 l G 052 512 A2)
- PCMFlash-modulöversikt (Module 50 täcker EDC17C64; J2534-kompatibilitet OpenPort 2.0 m.fl.)
- TuningverkstadSuppgift om ECU 04L906016GJ för DFSF/DFSD (Rolis Chiptuning)

*Allt ovan är publika data om en produktionsbil. Ändå: verifiera de ⚠️-markerade raderna mot
din egen bil — en Caddy 2018 med 75 PS-motor är ovanlig nog att katalogerna gissar.*
