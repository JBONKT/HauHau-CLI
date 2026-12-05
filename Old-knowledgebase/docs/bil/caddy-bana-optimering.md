# Få Caddyn att gå bättre på bana — allt, i prioritetsordning

> Deep research 2026-11-29. Bil: Caddy IV 2018, 2.0 TDI **DFSF** (75 PS / 225 Nm),
> **5-växlad MQ250**, oregistrerad banbil i amatörklass.
>
> Följeslagare: [caddy-2018-dfsf.md](caddy-2018-dfsf.md) (bilen),
> [egr-dpf-adblue-bana.md](egr-dpf-adblue-bana.md) (efterbehandling),
> [vw-obd-ecu-flash.md](vw-obd-ecu-flash.md) (mappning).
>
> ⚠️ = måste verifieras på din bil (modulens SW-version, PR-koder, lådkod). Kodningsvärden
> skiljer sig mellan ABS-modulens revisioner, även inom samma modellår.

---

## 0. Sanningen om ordningen

En Caddy 2.0 TDI med 225 Nm blir inte snabb av att ESP:en går att stänga av. Den blir snabb
av:

1. **Lättare bil** — vikt är den enda "effektökning" som även förbättrar bromsar, däck och
   bränsleförbrukning samtidigt.
2. **Däck och grepp** — inklusive **diffbroms**, som är den enskilt största
   framkomlighetsvinsten på en framhjulsdriven bil.
3. **Bromsar som håller ett helt pass** — annars kör du två varv och sedan cruiser du.
4. **Kylning** — annars tar passet slut av temperatur, inte av varvtid.
5. **Föraren** — stolen, ratten, pedalerna, växellänkaget. En Caddy med 130 hk och en förare
   som sitter fast kör ifrån en med 180 hk och en som glider omkring.

Kodningen (ESP/ASR/start-stopp) handlar inte om effekt. Den handlar om att **bilen slutar göra
saker du inte bett om** — och det är värt mer än det låter.

---

## 1. Kodning och avstängning — vad du faktiskt kan stänga av

Allt i den här tabellen görs med **VCDS** (eller OBDeleven). **Spara originalkoden först** —
Auto-Scan + skärmdump på varje modul innan du ändrar en byte.

| System | Hur | Vad det ger | Risk |
|---|---|---|---|
| **Start/Stop** | Gateway (19) → Adaptation → "Start/stop voltage limit" (**7,6 V → 12 V**). På PQ25 kan posten ligga i 19 eller 61 ⚠️ | Motorn stannar aldrig vid rödflagg/pit | Ingen — men ladda batteriet mellan passen |
| **ASR (antispin)** | **Knappen** i panelen: ett tryck = ASR av. Tvåstegs system | Hjulen får spinna ur kurva | Låg |
| **ESP (antisladd)** | Kräver **kodning** i ABS-modulen — knappen stänger bara ASR. PQ25 använder **Bosch ESP 9.0i** med lång kodning (18 byte) ⚠️ | Bilen slutar bromsa enskilda hjul mitt i kurvan | **Medel** — spara koden, och notera att vissa moduler slår på ESP igen över ~50–70 km/h |
| **ABS** | Kan kodas bort (variant "ABS only") | — | **Avrådes.** ABS ger dig bromsning utan låsta hjul, särskilt i blött och vid inbromsning över krön. En del klasser kräver att ABS sitter kvar |
| **Hill hold** | 03 ABS → Coding **byte 16 bit 0** (eller byte 25 bit 0/1 på äldre) ⚠️ | Inget fasthåll som bråkar vid start | Låg |
| **TPMS (indirekt)** | CAN-installationslistan (kanal 61): dra av **512** från värdet | Ingen varning med racehjul | Låg |
| **Bältespåminnelse / dörrping** | 17 Instrument → Coding | Mindre pling i cupén | Ingen |
| **DRL / comfort-blink / cornering light** | 09 Centralelektrik → Coding | Mindre ström, mindre distraktion | Ingen |
| **Backspegelvärme, sätesvärme, elrutor bak** | 09 / 42 / 52 → Coding | Några ampere till generatorn | Ingen |

### Om ESP — läs det här innan du kodar

- **Tvåstegs logiken:** ett tryck på ESP-knappen = ASR av (antispin). ESP (antisladd) kräver
  kodning. Det är därför "jag tryckte på knappen" inte räckte.
- **Koda till en annan variant** är den vanliga vägen: ABS-modulens långa kodning beskriver
  vilken utrustningskombination bilen har (ABS / ASR / EDL / ESP), och genom att välja en
  variant utan ESP stängs den av. **Skriv upp originalkoden i klartext i din egen
  dokumentation** — den är din väg tillbaka.
- **ESP kan slå på sig själv** över en viss hastighet på vissa moduler. Testa på en säker yta
  innan du litar på det på banan.
- **Behåll ABS.** Att köra utan ABS på bana är en romantisk idé som kostar däck och
  bromssträcka. Klassregler kan också kräva det.

---

## 2. Vikt — den största enskilda vinsten

Caddy IV Väger ca **1 450–1 550 kg** i grundutförande. Realistiskt mål för en banbil:
**1 150–1 250 kg** utan bur, ner mot 1 100 med omfattande arbete.

| Post | Ungefärlig vinst |
|---|---|
| Inredning bak, säten, paneler, tak | 40–60 kg |
| **Ljuddämpningsmattor och asfaltmattor** (Caddy har mycket) | 25–40 kg |
| Reservhjul, domkraft, verktyg | 20–25 kg |
| **Klimatanläggning** komplett (kompressor, kondensor, rör, gas) | 12–18 kg, **plus bättre luftflöde genom kylaren** |
| Kupéfläkt/värmepaket, **extra värmare** (diesel-varianten har ofta en) | 5–10 kg |
| Lätt batteri (LiFePO4 eller litet AGM) | 8–12 kg |
| AdBlue-tank + pump | ~10 kg (se egr-dpf-adblue-bana.md) |
| Dämpmattor i dörrar, elslingor, onödig el | 10–20 kg |
| Lättare hjul (4 st) | 8–16 kg **oroterande** — värt dubbelt |
| Bogserkrok, extraljus, rails, onödigt glas | 5–15 kg |

**Placering slår vikt:** batteriet bak, bränsletanken sitter redan centralt, och Caddyn är
framtung. Flyttar du 15 kg bak är det mätbart i balansen.

---

## 3. Diffbroms — den största körbarhetsvinsten

En framhjulsdriven bil med öppen differential spinner på innerhjulet och du tappar hela
utgången ur kurvan. **Quaife ATB (QDF26R)** listas för **02J-B, 02R och 02S** — det vill säga
MQ250-familjen. ⚠️ Kontrollera din lådkod (0A4/02R/02S) mot tillverkarens lista innan du
beställer; "MQ250" är en familj, inte en låda.

- **Typ:** ATB/helical (Quaife) = mjuk, ingen plattlamell som slits, ingen oljebyte utöver det
  normala. För en 130–150 hk banbil är ATB det rätta valet.
- **Effekt på varvtid:** på en teknisk bana med mycket utgångar är detta ofta 1–3 sekunder per
  varv på en sådan här bil — mer än 20 extra hk.
- **Bieffekt:** bilen blir mer understyrd på ingång och mer överstyrd på utgång. Du måste
  justera körstil och framvagnsinställning samtidigt.

---

## 4. Fjädring och geometri

| Åtgärd | Not |
|---|---|
| **Coilover fram** | Kit finns för Caddy 2K (ST X från KW: 50–90 mm fram; SF Racing "Track" med **valfria camberplattor**; Titan SP-3). Välj ett kit med camberplattor — annars får du ingen camber |
| **Bak** | Caddy 2K har **bladfjäder** bak med separat stötdämpare. KW:s kit levereras med **justerbara schackel** — det är så du justerar höjd bak. Nya/omspända blad eller sänkningsblock är alternativet |
| **Camber fram** | −2,5° till −3,5° för semi-slick på bana. Utan plattor: slitsade fjäderben är ett hack, inte en lösning |
| **Toe fram** | 0 till lite toe-out (1–2 mm totalt) för turn-in; mer toe-out sliter däck på transport |
| **Bak** | Stel axel: toe och camber är i praktiken fasta. Justera med shims om möjligt |
| **Krängningshämmare fram** | Grövsta som passar; en styv framvagnsbussning gör mer än folk tror |
| **Bussningar** | Byt till polyuretan i bärarmar och bakaxelinfästning — glapp känns som "vandrande" bakvagn |
| **Motorfästen** | Mjukare originalfästen ger hjulhopp och dålig växling; styvare fästen är billiga varvtid |

---

## 5. Bromsar

| Åtgärd | Not |
|---|---|
| **Belägg** | Racebelägg (Carbotech/Pagid/PFC-klass) — största vinsten per krona |
| **Vätska** | DOT 4 race, byt före säsong och efter hårda pass |
| **Kylning** | Slangar från fronten till skivcentrum. Funktion, inte kosmetika |
| **312 mm fram** | Golf GTI-ok + hållare från 288 mm-versionen. ⚠️ **Flera Caddy-ägare rapporterar passningsproblem** med 312-hållare — mät innan du köper. Vinsten är märkbar i pedalmodulation och uthållighet |
| **Bak** | 272×10 solid räcker; racebelägg bak hjälper stabiliteten |
| **Bromsvåg/bias** | Större framskivor flyttar balansen framåt; ABS-modulen kompenserar, men räkna med att justera körstil |
| **Handbroms** | Ta bort vajrar/backar om klassen tillåter → vikt och mindre släp |

---

## 6. Kylning — det som avgör hur många varv du kör

| Åtgärd | Varför |
|---|---|
| **Intercooler** | Före mer laddtryck. En 75 PS har liten original-IC |
| **Oljekylare** | Dieseln dör av oljetemp; mät den |
| **Kylarflöde** | Ta bort AC-kondensorn (sitter framför kylaren) och täta kanterna så luften måste genom kylaren |
| **Huvventiler/utsläpp** | Varm luft ut ur motorrummet; enkelt och effektivt |
| **Olja** | Rätt spec (VW 507.00), byt oftare än intervall, **kolla nivå före varje pass** |
| **Vatten** | Kylarvätska med rätt blandning; lufta ordentligt efter EGR-borttagning |

---

## 7. Motorn och mappen

| Åtgärd | Not |
|---|---|
| **EGR/DPF/AdBlue bort** | Se [egr-dpf-adblue-bana.md](egr-dpf-adblue-bana.md) — sänker EGT och mottryck, tar bort regenereringar |
| **Mapp inom lådans tak** | **225 Nm original, MQ250 specad 250 Nm.** 280–300 Nm toppvrid med uppgraderad koppling är den hållbara nivån |
| **Varvstopp/vmax** | Bort i mappen |
| **Torque limiter per växel** | Finns i EDC17 som skydd (mjuk start på 1:an/2:an). På bana vill du ha den lyft — men den finns av ett skäl: lådan. Höj försiktigt |
| **Rökbegränsare** | Behåll. Utan DPF syns all sot, och sot = värme |
| **EGT-modell** | Behåll. Skyddsstrategierna styrs av den |
| **Post-injection** | Bort (oljeutspädning) |
| **Insug/spjäll** | Rengör när EGR ändå är borta |

---

## 8. Växellåda, koppling, reglage

| Åtgärd | Not |
|---|---|
| **Short shifter** | Kit finns för 02S/0A4; billigt och gör växlingarna snabbare |
| **Koppling** | Uppgraderad organisk eller sinterlamell när vridet ökar. **DMF → SMF** ger mer rassel och hårdare stötar i lådan — på en MQ250 med 250 Nm-tak är det en avvägning |
| **Växellådsolja** | Byt oftare på bana; 1,7 l **G 052 512 A2** |
| **Oljekylning låda** | Inte standard; övervägs först om du ser höga temperaturer |
| **Utväxling** | Billigaste "gearingbytet" är **hjuldiameter**. Mindre rullomkrets = kortare utväxling = bättre accel, sämre toppfart |
| **Pedaler** | Häl-tå är svårt i en Caddy; pedalbocksförlängning eller justerbart gasrulle gör det möjligt |

---

## 9. Säkerhet och förarmiljö (görs först, inte sist)

| Post | Not |
|---|---|
| **Bur** | Klasskrav nästan alltid; byggs innan inredningen plockas ur, inte efter |
| **Stol + 6-punktsbälte** | Detta är varvtid: du sitter still och känner bilen |
| **Brandsläckare / system** | Klasskrav |
| **Huvudströmbrytare** | Klasskrav, och den ska döda generatorn också |
| **Ratt** | Mindre diameter + rattnav som passar buren |
| **Airbags** | Ta bort är vanligt på banbil. **Räkna inte med att bilen är körbar på väg efteråt**, och kontrollera klassreglerna |
| **Backspeglar** | Interiörspegel + två yttre räcker; innerbackspegeln kan bort |

---

## 10. Byggordning — den här ordningen sparar pengar

```
1. Säkerhet (bur, stol, bälte, släckare, huvudströmbrytare)
2. Vikt (inredning, ljuddämpning, AC, batteri)
3. Bromsar (belägg, vätska, kylning)
4. Hjul + däck + camber
5. Diffbroms (Quaife) + koppling
6. Fjädring (coilover + bladfjäder bak)
7. Kylning (IC, oljekylare, kanaler)
8. Kodning (start/stopp, ESP/ASR, hill hold, TPMS)
9. Efterbehandling bort + mapp
10. Reglage (short shifter, pedal, ratt)
```

Kodningen ligger medvetet sent: den ger noll varvtid i sig. Den gör bilen **förutsägbar**, och
förutsägbarhet är det som gör att du kan köra på gränsen.

---

## 11. Vad du inte ska göra

| Fälla | Varför |
|---|---|
| **Koda bort ABS** | Du förlorar mer än du vinner, särskilt i blött |
| **Koda utan att spara originalkoden** | En ABS-modul med fel kod går i limp och ibland inte att återställa utan VAS/ODIS |
| **Trimma bortom lådans tak** | MQ250 klarar 250 Nm; kopplingen är säkringen |
| **Större turbo före kylning** | Dyrare haveri, ingen varvtid |
| **Ta bort termostaten** | Motorn går kall, smörjningen blir sämre |
| **Bygga 312 mm utan att mäta** | Rapporterade passningsproblem på Caddy |
| **Lita på att ESP-kodningen håller överallt** | En del moduler slår på ESP igen över en viss hastighet — testa |
| **Lämna bilen utan laddning** | Med start/stopp av och mycket el ur → batteriet är alltid halvt. Underhållsladdare |

---

## 12. Källor

- **Ross-Tech / VCDS-forum**: ASR vs ESP (knappen stänger ASR, ESP krävs kodning), hill hold
  (byte 16 bit 0 / byte 25), CAN-installationslistan för TPMS
- **MyPolo-wikin**: VCDS lång kodning för **Bosch ESP 9.0i på PQ25** (18-byte lång kodning)
- **TDIClub**: "ABS Coding to Disable ESP" (variantbyte ABS/ASR/EDL → ABS only)
- **VCDS/OBDeleven-guider**: start/stopp via gateway-adaptation, spänningsgräns 7,6 V → 12 V;
  batterikodning påverkar om S/S är aktivt
- **VW T6-forum**: erfarenhet av att S/S-avstängning inte syns som ändrad kodning, bara som
  readiness-bit
- **Quaife / Darkside / AwesomeGTI**: **QDF26R** ATB-diff för 02J-B, 02R, 02S (MQ250)
- **KW/ST, SF Racing, Titan**: coilover-kit för Caddy 2K, camberplattor som tillval, KW
  justerbart schackel bak (bladfjäder)
- **Darkside Developments**: "Low speed 1st/2nd gear lag" och torque limiter-höjning är egna
  steg i deras TCU/ECU-arbete; torque limiter-mappar ligger ofta i flera lager
- **Tuningbot**: torque limiter-mappar — en höjd begäran klipps tyst av nästa limit; hitta alla

*Allt ovan är mekanik och kodning, inte magi. Den enskilt största vinsten för din bil är vikt
och en diffbroms — inte att ESP-lampan lyser.*
