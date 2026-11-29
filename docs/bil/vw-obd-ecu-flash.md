# OBD-adaptrar för att flasha ECU på VW — genomgång

> Sammanställt 2026-11-29 från publika källor (tillverkardokumentation, återförsäljare,
> forum, Ross-Tech/OBDeleven-dokumentation). Kontrollera alltid **din** ECU mot verktygets
> supportslista innan du skriver — "VW-stöd" betyder sällan "alla VW".

## Snabbfakta

| | |
|---|---|
| Vad som krävs | Ett **J2534-gränssnitt** (kabel) + **programvara med modul för din ECU-familj** (ofta köpt per familj) |
| Protokoll | KWP2000 / TP2.0 på äldre bilar, **UDS** på nyare; seed/key-åtkomst per ECU |
| Vanligaste VW-familjer | M3.8, M5.9, ME7.x, MED9.1, EDC15, EDC16, **EDC17/MED17 (TPROT)**, Simos 18/19 |
| Skrivs via OBD? | Ja på de flesta äldre; **nej/ibland** på TPROT-skyddade (EDC17/MED17 senare, Simos 18) där bench eller boot krävs |
| Checksummor | Måste räknas om efter varje ändring — verktyget gör det, eller du i WinOLS |
| Billigaste legitima vägen | Tactrix **OpenPort 2.0** + **PCMFlash**-modul(er) |
| Officiell väg | **ODIS-E** (VW:s egen offline-flash) — inte ett tuningverktyg |
| Fungerar **inte** | VCDS/OBDeleven — de kodar och diagnostiserar, de flashar inte |

## Vad "flasha via OBD" faktiskt innebär

Du ansluter en J2534-kabel i diagnosuttaget och pratar med ECU:n över CAN/K-line. Verktyget
gör i tur och ordning: identifierar ECU (HW/SW-nummer), begär åtkomst (seed/key), laddar ner
befintlig flash, skriver ny flash, räknar om checksummor, startar om styrdonet.

Tre saker avgör om det går **utan** att ta ut boxen:

1. **Protokoll** — gamla bilar (KWP2000/TP2.0) är generösa; UDS-bilar kräver att verktyget
   känner till just den SW-versionen.
2. **TPROT** (Bosch TriCore Protection) — infördes med MED17/EDC17. På senare versioner
   (TPROT v8+) svarar ECU:n "tuning protection active" och vägrar OBD-skrivning. Då krävs
   **bench** (boxen på bänk, via kontakten) eller **boot** (öppna boxen, boot-pin).
3. **Låsningar** — immobilizer/virgin/cloning rör EEPROM-området, som OBD normalt inte når.

### OBD / Bench / Boot — när man använder vad

| Jobb | Rekommenderad metod | Varför |
|---|---|---|
| Stage 1 på en ECU som stöds | **OBD** | Snabbt, ingen demontering, verktyget fixar checksummor |
| Full backup före allt arbete | **Bench** | Komplett flash *och* EEPROM i en läsning |
| Immo off, virgin, kloning | **Bench** (eller boot) | Kräver EEPROM-området |
| ECU som slutat kommunicera (brickad) | **Boot** | Fungerar utan fungerande firmware |
| Låst TriCore / "tuning protection active" | **Bench eller boot** | Kringgår OBD-låset |

Det här är anledningen till att "OBD-flash" inte är en egenskap hos bilen utan hos
**kombinationen verktyg + ECU + mjukvaruversion**.

## Verktygsnivåer

### 1. Master-/verkstadsverktyg (dyrast, bredast)

| Verktyg | Kommentar |
|---|---|
| **Alientech KESS3** | Branschreferens för OBD. v5.017-serien har fyllt på VAG kraftigt, bl.a. **SIMOS19.3/19.6 via OBD**; har "Virtual Read" (läs via annan källa än OBD när ECU:n inte släpper). Dyr, licens per märkesgrupp. |
| **Autotuner** | Snabb, molnbaserad; VAG Simos18.x hanteras, ofta med "unlock" innan skrivning. Populär hos proffs som gör mycket VAG. |
| **Magicmotorsport Flex** | Master-verktyg i samma klass, stark på bänk/boot-protokoll. |
| **CMD Flash** | Klassisk master, bra bänkstöd, anses ha god support. |
| **BitBox** | Stark på just VAG/Bosch; används mycket för MEDC17-arbete. |

Typiskt för proffsverktygen: dongel, licens per märke, uppdateringar, inbyggd checksumfix,
och **protokoll för bench/boot** i samma gränssnitt.

### 2. Mellanklass — J2534-kabel + modulär programvara

| Verktyg | Kommentar |
|---|---|
| **PCMFlash** | Windows-programvara som säljs som **moduler** (en per ECU-familj) och körs över ett J2534-gränssnitt. Testade adaptrar: **Tactrix OpenPort 2.0**, Mongoose/MongoosePro JLR, Teradyne GNA600 (VCM1), Mazda VCM2. Bosch **MEDC17-modulen** (bootloader) klarar VAG MEDC17 — inklusive EEPROM-arbete och **kloning** (via myntsystem). Billigaste vägen till seriös täckning. |
| **Foxflash / KT200 / PCMtuner** | Kina-tillverkade men fungerande kit; OBD + bench + boot i samma box. Stöd för Simos 18.1 både via OBD och boot finns dokumenterat. Kvaliteten på klämmor/kablar varierar. |
| **Autotuner/Flex "lite"-varianter** | Samma mjukvara, lägre pris, färre protokoll. |

### 3. Budget och äldre

| Verktyg | Kommentar |
|---|---|
| **MPPS v16–v21** | Klassiker för EDC15/EDC16/ME7 via OBD. Nästan allt som säljs är **klon**; kända problem med skadliga/felaktiga binärer och "brickar" ECU. Fungerar ändå ofta för äldre VAG. |
| **Galletto 1260/54, KWP2000+** | Samma generation, samma klonrisk. |
| **BitBox/Galletto på bänk** | För ME7/EDC15 där OBD är låst — boot-pin + 1 kΩ, 12 V-matning. |

### 4. Officiellt och "inte flash"

- **ODIS-E** — VW:s eget verktyg för offline-flash av originalprogramvara (SVM-uppdateringar).
  Legitimt, dyrt, kräver åtkomst till VW:s filer; används för att **återställa** en bil, inte
  för tuning.
- **VCDS (Ross-Tech)** — kan koda, adaptera och logga men **inte flasha**. Ross-Tech:s egen
  FAQ: de har utrett flashning och avstått (kryptering + licensfrågor); VCDS kan inte ändra
  laddtryck, tändning, varvtalsgräns eller hastighetsgräns.
- **OBDeleven** — samma sak: kodning/adaptation, inte flash.

## VW ECU-familjer — vad som normalt går via OBD

| Familj | Typisk bil | OBD-flash | Not |
|---|---|---|---|
| M3.8 / M5.9 | VW/Audi tidigt 90-tal | Oftast ja | Enkla, små filer |
| **ME7.1/7.5** | 1.8T (A3/Golf/Passat, TT) | Ja | Boot-läge om ECU:n är låst eller brickad |
| **EDC15** | 1.9 TDI (VP37/VP44) | Ja | Klassisk MPPS/Galletto-mark |
| **EDC16** | 2.0 TDI (PD/CR tidig) | Ja, oftast | Vissa varianter vill ha bench |
| **MED9.1** | 2.0 TFSI (EA113) | Ja | Populär tuning-ECU |
| **EDC17 / MED17** | 2009→ | Ja **om** verktyget klarar TPROT-versionen | TPROT v8+ → bench/boot; kloning/immo kräver bench |
| **Simos 18.x** | 1.8/2.0 TSI MQB (EA888 gen3) | Delvis | Kräver "unlock"; annars bench/boot |
| **Simos 19.x** | EA211 evo m.fl. | Ja med KESS3 (v5.017+) | Nytillkommet via OBD |
| **DSG DQ200/DQ250/DQ500** | TCU | Ja med stöd i verktyget | TCU-flash är eget licensområde |

Tabellen är en **förväntan**, inte ett löfte: samma familj kan ha både OBD-öppen och
OBD-låst SW-version. Slå upp HW/SW-numret i verktygets lista.

## Vad du behöver utöver adaptern

- **Stabil 12 V** — batteriladdare inkopplad. Ett spänningsfall mitt i skrivningen är det
  vanligaste sättet att brick:a en ECU.
- **Bärbar PC** med Windows, USB-drivrutiner för J2534-kabeln, och **avstängt strömsparläge**.
- **Backup först** — original-bin, namngiven med VIN + HW/SW.
- **Checksummehantering** — verktyget fixar oftast; annars WinOLS. Fel checksumma = bilen
  startar inte.
- **Nätverk** — Autotuner/KESS3 och klonverktyg vill ofta prata med en server (unlock/credits).
- **Bench-/boot-harness** om du ska röra EDC17/MED17 på allvar: kontaktdon, 12 V, jord,
  boot-pin med 1 kΩ.

## Risker och verkliga fel

| Problem | Orsak |
|---|---|
| "Tuning protection active" | TPROT-version nyare än verktygets stöd → bench/boot |
| ECU död efter skrivning | Strömavbrott, fel checksumma, fel fil (annan HW) |
| Bilen startar inte men kommunicerar | Immo/EEPROM-område påverkat |
| Verktyget hittar ingen ECU | Fel J2534-drivrutin, tändning av, K-line-bil med CAN-kabel |
| Skrivning "lyckas" men inget händer | Låst/flashskyddad ECU, eller fil för annan SW-version |
| Klonverktyg skadar ECU | Känd risk: modifierade binärer och utebliven checksumfix |

**Gyllene regel:** kan du inte läsa ut originalet, skriv inte.

## Klonmarknaden

MPPS, KESS, PCMFlash och till och med ODIS förekommer som kloner. Signaler: pris långt under
listpris, krav på att stänga av antivirus, dongel som "måste vara i", ingen versionshistorik.
Konsekvenserna är inte bara utebliven support — det finns dokumenterade fall där klonade
verktyg skrivit fel data och lämnat ECU:n okommunicerande.

## Juridik — vad som gäller för en banbil

Det som styr är **om bilen är registrerad för väg** eller inte, inte vad den används till.

**Ren banbil (avställd/oregistrerad, transporteras på trailer):** typgodkännande,
emissionskrav och besiktningsregler är inte tillämpliga. DPF/EGR-borttagning, racekatalysator
eller inget avgassystem alls, större turbo, E85 — allt är fritt ur myndighetsperspektiv. Det
som återstår är tre saker som faktiskt kan stoppa dig:

- **Klassregelbalken.** SBF/DMSB:s reglemente (eller time attack-/märkesklassens) begränsar
  ofta mer än lagen: effekt/varvtal i vissa klasser, krav på original ECU-box, förbud mot
  viss elektronik, vikt/effekt-förhållande. Läs klassens regler innan du bygger — det är där
  de flesta överraskningarna sitter.
- **Buller.** Banorna har dB-gränser (ofta 95–100 dB vid förbifart, striktare på vissa
  kvällar). Ett raceavgassystem kan klara effekten men fälla dig i bullermätningen.
- **Försäkring och garanti.** Trafikförsäkring gäller inte på banan, och
  vagnskade-/banförsäkringar har nästan alltid undantag för modifierad programvara.
  Tillverkarens garanti faller oavsett.

**Registrerad bil som också körs på bana:** då gäller allt ovan — fordonet ska uppfylla
avgaskraven vid besiktning, DPF/EGR-off är olagligt, och effektökning över gränserna kräver
registreringsbesiktning. Många kör dubbla mappar (en besiktningsmapp, en banmapp) just därför.

## Vad som skiljer banmappning från gatumappning

Samma verktyg, andra mål — och det påverkar vilket stöd du behöver:

| | Gata | Bana |
|---|---|---|
| Mål | Mellanregister, körbarhet, förbrukning | Hållbarhet vid **ihållande** full last, värme |
| Viktigast att logga | Lambda, misständning | **IAT**, oljetemp, knackretard, bränsletryck över hela passet |
| Kylning | Räcker oftast | Intercooler/oljekylare är en del av mappningen, inte ett tillval |
| DTC | Ska vara rena | Får suppressas fritt (ingen besiktning) |
| ECU-åtkomst | OBD räcker oftast | Läs alltid ut **full** backup via bench/boot innan första skrivningen |

Praktiska följder för VW:

- **Ta en full bench-läsning först**, även om du tänker skriva via OBD. Utan originalfil är en
  brickad box vid bankörning = bärgning i stället för nästa pass.
- **DSG (DQ250/DQ500) har momentgränser** som slår i före motorn på bana. TCU-flash är ett
  eget licensområde hos alla masterverktyg — räkna med det i budgeten.
- **EA888 gen3 (Simos 18.x)** kräver unlock innan skrivning; satsa på ett verktyg som gör
  unlock + bench i samma sits, annars står du där med en box du inte kommer åt.
- **Loggning är halva jobbet.** Verktyget som flashar är sällan det som loggar bäst — VCDS
  eller en separat logger duger utmärkt vid sidan av.

## Rekommendation

| Du är | Köp |
|---|---|
| Nyfiken hemma på äldre VAG (ME7/EDC15/EDC16) | **OpenPort 2.0 + PCMFlash**-modul, eller en MPPS (med klonrisk medveten) |
| Ska göra många bilar, inkl. MQB | **Autotuner** eller **KESS3** med VAG-licens |
| Verkstad som möter brickade boxar | **Flex/CMD/BitBox** med bench- och bootprotokoll + harness |
| Ska bara koda/diagnostisera | **VCDS** eller **OBDeleven** — flashar inte, men det är inte uppgiften |

## Din bil: Caddy 2018, 2.0 TDI **DFSF**, 5-växlad

| | |
|---|---|
| Motor | 2.0 TDI, **EA288**, kod **DFSF**, 1 968 cm³ |
| Effekt/vrid | **75 PS (55 kW) @ 2 400–4 500 rpm**, **225 Nm @ 1 200–2 300 rpm** |
| Euro | 6 (DPF), manuell låda |
| **Styrdon** | **Bosch EDC17C64**, VW-delnr **04L906016GJ** (enligt tuningverkstads uppgift — verifiera med VCDS/diagnos) |
| Låda | **5-växlad MQ250** (0A4/02R/02S-familjen), **konstruerad för max 250 Nm** |
| Verktyg | **PCMFlash Module 50** (uttalad EDC17C64/VAG-modul: OBD, OBD-vr och bench) + OpenPort 2.0 — eller KESS3/Autotuner om du vill ha unlock/VR inbyggt |

### Detta är den viktiga slutsatsen

Motorn är **samma EA288-familj** som 102 och 122 PS-versionerna, men **lådan är inte det**.
MQ250 (5-växlad) är specad till **250 Nm** — och bilen lämnar fabriken med 225 Nm. Du har
alltså ~25 Nm marginal i hela drivlinan innan du är utanför vad växellådan är byggd för.
En typisk "stage 1" på en 2.0 TDI landar på 300–340 Nm, vilket är **över** lådans
konstruktionstak. Det är kopplingen som får ta smällen, och på bana (upprepade
växlingar under full last) är det den som ger upp först.

Tre realistiska vägar:

1. **Toppvrid kvar kring 280–300 Nm**, uppgraderad koppling (och oljebyte i lådan oftare).
   Säker nog för amatörklass, billigast.
2. **Effekt uppåt i varvtal i stället för vridmoment.** En diesel ger effekt = vrid × varv;
   att flytta bränslet uppåt ger varvbart register utan att slå sönder lådan — men det höjer
   **EGT**, som är den andra gränsen (liten VTG-turbo under ihållande last).
3. **Byt låda** till 6-växlad MQ350 (02Q, specad 350 Nm). Rätt väg om du vill ha 340 Nm —
   men det är ett bygge, inte en mapp.

Verifiera **turbo och spridare** innan du jagtar 122 PS-siffror: 75 PS-varianten kan ha
mindre VTG-enhet, och då är 320 Nm varken hållbart eller ärligt.

### Bana, i prioritetsordning (inte motorn)

1. **Bromsar.** Caddy IV har 25 mm framskivor och 272 mm bak — bilen är byggd för leverans,
   inte för pass. Vätska (DOT 4 race), belägg, kylning. Ingen mappning kompenserar fade.
2. **Däck och vikt.** Caddy är lätt att strippa; vikt är varvtid rakt av.
3. **Kylning.** Intercooler före mer laddtryck. Oljetemp är ett måste att logga.
4. **DPF/EGR bort i filen** — på din bil helt lagligt och dessutom rätt ur ett banperspektiv:
   lägre mottryck och EGT, ingen sotätning. Se till att EGT-modellen i filen förblir rimlig
   så att skyddsstrategierna inte slår i i förtid.
5. **Loggning.** IAT, EGT, oljetemp, bränsletryck, knackretard över hela passet. Verktyget som
   flashar är sällan det som loggar bäst — VCDS duger vid sidan av.

### Amatörklass — det som faktiskt kan stoppa dig

Läs klassens reglemente innan du bygger (SBF/DMSB eller arrangörens time attack-klass): ofta
fri motor men krav på bur, bälte, brandsläckare, huvudströmbrytare och **original ECU-box**.
Bullergränsen på banan (ofta 95–100 dB) kan fälla ett rakt rör även om effekten är laglig.


- Ross-Tech FAQ (VCDS flashar inte, kan inte ändra mätarställning) — `ross-tech.com`
- Ross-Tech Wiki + OBDeleven-dokumentation om **SFD/SFD2** (Schutz Fahrzeug Diagnose, MQB Evo
  och MEB från ~2020/2024)
- Alientech/KESS3-releaseinfo: VAG SIMOS19.3/19.6 via OBD, v5.017-serien
- PCMFlash: modulesidor (`iobd.io/pcmflash-module-71`), J2534-kompatibilitet
  (OpenPort 2.0, Mongoose, GNA600, VCM2), myntsystem för VAG MEDC17-kloning
- Jämförelser: `chiptuning-tools.com`, `viezu.com` (KESS3 vs Autotuner vs Flex),
  `freetuningfiles.com` chiptuning-verktygsguide, MHH Auto-trådar
- OBD/bench/boot-tabellen och TPROT-förklaringen: sammanställd från tuningverkstäders
  guider (bl.a. "OBD, Bench or Boot Mode? How to Read and Write EDC17 and MED17")
- WinOLS-checksummor: `ecuhelpshop.com`-genomgång

*Källor är kommersiella och har egenintresse. Verifiera alltid mot ECU:ns HW/SW-nummer och
verktygets aktuella supportslista innan du skriver — och ta backup först.*
