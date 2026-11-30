# Digiprog 3 (DP3) — allt jag kunde hitta

> Sammanställt 2026-11-29 från publika källor (återförsäljare, manualutdrag, forum,
> supportslistor). En del uppgifter skiljer sig mellan säljare och mellan klon och
> original — det är markerat där det gäller. Se **Källor** i slutet.

## Snabbfakta

| | |
|---|---|
| Typ | Fristående handhållen programmerare för mätarställning (odometer) och EEPROM |
| Tillverkare | "Digiprog" (ursprung i Tyskland enligt marknadsföring; marknaden domineras av kloner) |
| Modellgeneration | Digiprog II → **Digiprog 3 / Digiprog III** (kallas även DP3) |
| Vanligaste mjukvaruversioner | v4.83a, v4.88, **v4.94** (nyast i omlopp) |
| Kräver PC? | Nej — egen LCD-skärm, meny och knappsats/touch |
| Anslutning | OBD-diagnosuttag **eller** direkt mot EEPROM-krets via adapter, även BDM och "cluster/box" |
| Språk | Deutsch, English, Español, Français, Português, Italiano, Türkçe, Nederlands |
| Standardlösenord vid start | `1` |
| Spänning/effekt | 12 V / ca 12 W (uppgift från återförsäljarlistning) |
| Prisnivå | ~179 USD (2014, v4.88) till ~198 USD (nyare listningar, 5–9 st) för klon; original dyrare |
| Uppdatering | Via serienummer — uppdateringar har tidvis kostat pengar (t.ex. kampanjpris för v4.83a) |

## Vad det är — och vad det inte är

Digiprog 3 är en **dedikerad mätarställnings- och EEPROM-programmerare**. Den läser och
skriver minnet i instrumentkluster (och en del andra moduler) för att ändra eller
återställa vägsträckan, och kan i vissa fall läsa/radera felkoder och göra service-reset.

Den är **inte**:

- en diagnosdator som en Autel/Launch — inga live-data, inga avancerade funktioner,
  inga adaptioner;
- en ECU-flasher (typ OpenPort/MPPS/WinOLS) — den rör inte motorstyrningens flash;
- ett verktyg som kräver att du kan programmera: den är avsedd att vara meny­styrd och
  "point and shoot", vilket också är dess svaghet (du ser inte vad den gör under skalet).

## Juridik — läs det här först

Att ändra mätarställning för att **vilseleda** en köpare är brottsligt i praktiken hela
världen: bedrägeri i Sverige, `49 U.S. Code § 32703` (odometer fraud) i USA, och
motsvarande regler i EU. Att "backa" en mätare före försäljning, leasing-retur eller
besiktning är precis den användning som lagstiftningen riktar in sig på.

Legitima användningsområden som verkstäder faktiskt har verktyget till:

- nytt eller reparerat instrumentkluster där mätarställningen måste föras över från det
  gamla klustret (dokumentera i servicebok/faktura);
- EEPROM-reparation efter vattenskada eller korrupt minne;
- återställning efter att en tidigare ägare eller en verkstad gjort fel;
- byte mellan km och miles, service-intervall.

Skriv alltid ned utgångsvärdet, nytt värde, VIN och orsak innan du rör minnet.

## Hårdvara och paket

Typisk paketlista (varierar mellan säljare):

- 1 × huvudapparat med LCD
- 1 × nätadapter (12 V)
- 1 × OBD2-kabel
- 1 × **ST01/ST04** EEPROM-adapterkort
- 1 × anslutningskablar till ST01/ST04
- 1 × drivrutins-/program-CD
- 1 × användarguide

**Adapterfamiljen** är det som avgör vad du klarar:

| Adapter | Användning |
|---|---|
| ST01 | ytmonterade kretsar (SOIC/SMD) — klämma eller lödad |
| ST04 | DIL/DIP-kretsar (through-hole) |
| ST05 / ST06 m.fl. | förekommer i större kit; olika klämtyper/pinout för olika kapslar |
| "Plug 1, 01/2 …" | märkning på OBD-adaptrar för olika märken; pinout skiljer sig mellan kit |

Användarrapporter om enheten: pekskärmen är trög och kräver ett "långsamt men inte för
långsamt" tryck — den är inte som en telefon. Menyn nås efter lösenord (`1`), och
språk/enhet (km/miles), ljusstyrka, volym och lösenord sätts i Setup.

## Anslutningssätt (det här är nyckeln till täckningen)

Supportslistorna anger för varje modell **hur** den programmeras. De vanligaste lägena:

- **Diagnostic / Diagnos** — via OBD-uttaget, ingen demontering.
- **Via Chip** — instrumentklustret (eller modulen) öppnas och EEPROM-kretsen läses
  direkt i adapter. Vanligast på äldre bilar.
- **Via Cluster & Box** — både kluster och en separat box behöver åtkomst.
- **Via BDM** — kretsen läses via BDM-anslutning (förekommer t.ex. på Saab 9-3 med 9S12).
- **Not Implemented** — modellen står i listan men funktionen finns inte.

Det förklarar varför samma märke kan vara "bara OBD" på en årsmodell och "bara chip" på
en annan.

## Täckning

Listorna är stora (1000+ rader) och ligger som PDF:er hos ÅF — se Källor. Exempel på vad
som faktiskt står i dem:

- VW Golf 4 alla modeller (diagnos), Golf 4 med 24C08 (chip), Golf 5 **endast till och
  med augusti 2006** (diagnos), Golf Visteon (diagnos), VW LT (cluster-diagnos)
- Rover Range Rover 2001/2002 (chip), Range Rover (chip), Mini Cooper till sept 2003
- Saab 9-3 (chip), 9-3 med 24C02 (chip), 9-3 med 9S12 (BDM), 9-3 2003 (chip), 9-5 (chip),
  Saab 900 "Not Implemented"
- Seat Altea/Leon/Toledo (diagnos), SsangYong Rexton (chip)

Mönstret: **styrkan ligger i bilar från ungefär 1995–2010**. Nyare bilar med CAN, gateway,
låsta processorer och kryptosignaturer är i stort sett utanför räckvidden — det är därför
moderna verktyg (OBDSTAR, Autel, ACDP, CG) finns.

Enheterna beskrivs som "cars, trucks and motorcycles" i marknadsföringen, men de verkliga
listorna är övervägande personbilar/lätta lastbilar; tunga fordon och mc förekommer men är
inte där styrkan sitter.

## Arbetsflöde i stora drag

1. Slå upp modellen i supportslistan och notera **anslutningssätt** och vilken adapter som
   krävs.
2. **Läs och spara originalet först.** Originaldata är din enda väg tillbaka.
3. Gör ändringen (mätarställning eller EEPROM-innehåll).
4. Skriv tillbaka, montera, och verifiera i klustret **och** i en diagnosdialog om bilen har
   flera ställen som lagrar sträckan (kluster, ECU, ABS, nycklar).
5. Dokumentera: utgångsvärde, nytt värde, VIN, orsak, datum, vem.

Säkerhet vid EEPROM-arbete (från manualutdrag och forum):

- Koppla **alltid** kretsen till ST01/ST04 **innan** adaptern ansluts till apparaten — ESD
  och potentialskillnad dödar kretsar.
- Löd aldrig med adaptern inkopplad i programmeraren.
- Rengör kretsbenen; oxid är den vanligaste orsaken till dålig läsning.

## Vanliga fel och felsökning

| Symptom | Trolig orsak |
|---|---|
| Läser bara `FF FF FF …` | Dålig kontakt: smutsiga ben, glapp klämma, billig/fel kabel, fel pinout |
| "Connection failed" via OBD | Fel adapter/plug för märket, tändning av, bilen kräver chip-vägen i stället |
| Mätaren visar fel efter skrivning | Värdet finns på fler ställen (ECU/ABS/nyckel) — eller checksumman räknades inte om |
| Uppdatering vägrar | Serienummer okänt för servern, eller klon (kloner kan inte uppdateras hos originaltjänsten) |
| Pekskärmen hoppar över val | Tryckrytmen; använd långsammare, distinkta tryck |
| Enheten "dör" mitt i skrivning | Dålig strömförsörjning — använd nätadaptern, inte bara OBD-matning |

Ett genomgående forumssvar: när något inte läser är det **nästan alltid kontakten**, inte
apparaten — men när en klon väl slutat läsa är den ofta en "doorstop".

## Original vs klon

Marknaden är översvämmad av kloner; i praktiken säljs nästan allt på AliExpress/eBay som
"Digiprog 3 v4.94" för ~200 USD och är en klon. Signaler:

- **Klon:** ingen dokumentation för pinout, andra trådfärger än originalets kablar, inga
  uppdateringar från originaltjänsten, varierande kvalitet på klämmor (vilket ger just
  `FF`-läsningarna).
- **Original:** serienummer som går att uppdatera, dokumentation, support.

Priset är den enklaste ledtråden: ett äkta kit ligger i en helt annan prisklass.

## Alternativ (om du ska köpa något idag)

| Verktyg | Styrka |
|---|---|
| OBDSTAR X300M / ODO Master | OBD-baserad mätarställning på nyare bilar, brett sortiment |
| Autel (IM/odometer-moduler) | ekosystem, support, uppdateringar |
| Yanhua ACDP (+ moduler) | kluster/BMW-CAS m.m., modulärt |
| CG Pro / CG100 | EEPROM/kluster, vanligt i verkstäder |
| Digimaster 3 | direkt konkurrent till DP3, chip + diagnos |
| OpenPort/MPPS + WinOLS | **annan** uppgift: ECU-flash, inte mätarställning |

Digiprog 3:s enda kvarvarande fördel är att den är snabb och underhållsfri på **äldre**
fordonspark — ingen laptop, inga licenser, inget internet.

## Källor

- Produkt-/specsidor: `alibaba.com/product-insights/digiprog3-odometer-programmer.html`,
  `autodiagnosticsolutions.com`, `autoecupart.net`, `obdexpress.co.uk`, `uobd2.net`
- Manualutdrag (paketlista, säkerhet, Setup, lösenord): PDF "Mileage Correction & EEPROM
  Programmer (Digiprog 3 Style)" samt `manualslib.com/manual/1238981/Digiprog-Iii.html`
- Supportslistor (PDF): `autotools.co.za/Digiprog_3_list.pdf`,
  `vvdishop.com/upload/pro/digiprog-3-supported-model-list.pdf`,
  `forobd2…/v4-94-digiprog-3-added-car-list.pdf`, `slideshare.net` (Digiprog III)
- Felsökning/original vs klon: MHH AUTO-trådar (`Digiprog 3 don't read eeprom`,
  `Digiprog 3 help`), `digiprog-3.weebly.com`
- Jämförelser: `blog.obdii365.com` (OBDSTAR vs Yanhua vs Digiprog), Reddit-trådar om
  X300M vs Digiprog 3
- Juridik: `49 U.S. Code § 32703`, NHTSA/state consumer pages om odometer fraud

*Uppgifterna är sammanställda från kommersiella sidor med egenintresse — behandla
årstalsgränser och "supports all cars" som marknadsföring, inte som fakta. Kontrollera
alltid mot bilens faktiska kluster/EEPROM innan du skriver.*
