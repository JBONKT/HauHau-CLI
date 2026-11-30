# Driftsäkerhet på bana: EGR, DPF och AdBlue på EA288 (Caddy 2.0 TDI, DFSF)

> Sammanställt 2026-11-29 för en **oregistrerad banbil** i amatörklass.
>
> **Rättelse mot tidigare anteckning:** bilen har **SCR/AdBlue** — VW:s egen Caddy-broschyr
> anger **9 liter AdBlue** för alla tre 2.0 TDI-versionerna inklusive 75 PS, och DPF som
> standard. Det påverkar jobbet: det är tre system, inte två.
>
> **Om bilen är registrerad för väg:** då är allt i § 4–5 olagligt (DPF/EGR/SCR-borttagning
> är precis vad besiktning och roadside-test letar efter). Det här dokumentet förutsätter
> oregistrerad banbil som transporteras på trailer.

---

## 0. Kort svar

| Åtgärd | Effekt på bana | Driftsäkerhet | Svårighet |
|---|---|---|---|
| **EGR bort** (HP + LP) | Liten direkt effekt, men ren insug och högre syrehalt vid last | **Hög** — inget sot, inga fastbeckade spjäll | Medel (mekaniskt + kalibrering) |
| **DPF bort** | **Märkbar** — mottrycket faller 8–15 psi, tillåter mer laddtryck/bränsle | **Hög** — inga regenereringar mitt i passet | Medel (downpipe + kalibrering) |
| **AdBlue/SCR bort** | Ingen effekt | **Hög** — 9 kg vätska, pump och doseringsventil som kan fälla bilen i limp | Låg (mekaniskt) + kalibrering |
| **Post-injection bort** | Liten | **Hög** — oljeutspädningen försvinner | Ingår i kalibreringen |
| **Behåll EGT-modellen** | — | **Kritiskt** | Ingår |

Den stora vinsten är inte toppeffekt — det är att **bilen inte längre gör saker mitt i ett
pass** som du inte bett om: regenerering, AdBlue-dosering, EGR-ventil som fastnar.

---

## 1. Vad som faktiskt sitter på bilen

EA288 (alla 2.0 TDI i Caddy IV, inkl. 75 PS):

| System | Utförande |
|---|---|
| **EGR** | **Dubbel krets**: högtrycks-EGR (kyld, före turbo) **och** lågtrycks-EGR (kyld, tar gas **efter DPF**) |
| **Efterbehandling** | Nära motorn: genomströmningskatalysator + **wall-flow DPF** i samma enhet |
| **SCR** | **AdBlue, 9 l tank**, doseringsventil, 2 NOx-sensorer |
| **Sensorer** | **4 EGT-sensorer**, lambdasond, NOx före/efter, DPF-differenstryck, MAF/MAP |
| **Styrdon** | Bosch EDC17C64 |

Två saker som är lätta att missa:

1. **Lågtrycks-EGR tar sin gas efter DPF.** Tar du bort DPF måste LP-EGR-kanalen stängas
   **mekaniskt** också — annars drar motorn avgaser genom en öppen kanal där filtret satt.
2. **EGT-sensorerna används av skyddsstrategierna**, inte bara av regenereringen. Tar du bort
   dem tappar styrdonet sin temperaturbild och går i skyddsläge. **Svetsa bosses i downpipen
   och behåll alla fyra** — det är den enskilt viktigaste detaljen i hela jobbet.

---

## 2. Varför varje system kostar på bana

| System | Kostar genom | Konkret på bana |
|---|---|---|
| **EGR** | Sot + het gas tillbaka i insuget | Insugssot, igensatta spjäll, sämre syrehalt vid full last — och EGR-ventilen är en känd fastbeckningspunkt |
| **DPF** | **Mottryck 8–15 psi** + regenereringar | Mottrycket stjäl effekt hela tiden; regenerering mitt i ett pass = EGT-spik, effektbortfall och **oljeutspädning** |
| **SCR/AdBlue** | 9 l vätska + pump + doseringsventil | Nivå-, kvalitets- och tryckfel som ger limp; vätskan fryser och åldras |
| **Post-injection** | Bränsle i cylindern efter förbränning | Höjer EGT för regenerering/SCR — och späder oljan. Olja som tappar viskositet = lagerhaveri |

---

## 3. Ordning att göra det i (beroendena är inte valfria)

```
1. Diagnostik + backup      →  läs ut hela ECU-filen, spara med VIN
2. Mekaniskt: DPF/LP-EGR/SCR →  hårdvaran först
3. Kalibrering               →  först när hårdvaran är borta
4. Verifiering i två pass    →  logga, läs felkoder, mät EGT
```

**Mismatchen är den vanligaste dödsorsaken:**

- **Kalibrering utan hårdvarubyte** → ECU:n slutar regenerera, filtret sotar igen på några
  tusen km, mottrycket skenar, EGT sticker, turbon tar stryk.
- **Hårdvarubyte utan kalibrering** → **P2002 / P244A / P244B** och limp direkt, plus
  boost-overshoot eftersom mottrycket plötsligt föll.

---

## 4. Mekaniskt

### EGR

- **Högtrycksventilen** sitter i insugsmanifolden. Antingen blindlock vid ventilen eller
  ersättningsrör; i båda fallen ska ventilen **kodas bort** så ECU:n inte jagar en stängd ventil.
- **Lågtryckskretsen** har egen kylare och ventil. Den måste stängas vid sin anslutning —
  särskilt efter DPF-borttagning, eftersom kanalen annars är öppen mot avgassystemet.
- **Kylvattenlooparna** till EGR-kylarna ska kopplas ihop (bygel), inte lämnas öppna. Luftficka
  = kokning.
- Rengör insuget och spjällen medan det är isär. Sotet som redan sitter där försvinner inte av
  att EGR:en stängs av.

### DPF

- Ersätt enheten med **downpipe** (eller race-katalysator om klassreglerna kräver synlig kat).
- **Behåll alla fyra EGT-sensorer** i downpipen (§ 1). Detta är punkten där folk sparar en
  timme och förlorar en motor.
- **DPF-differenstrycksensorn** kan lämnas elektriskt inkopplad om kalibreringen annars sätter
  felkod — men den får inte vara inkopplad mot ett rör där det inte finns något tryckfall om
  kalibreringen fortfarande läser av den. Följ din kalibrerares instruktion, inte ett forum.
- Räkna med att **bullret ökar** — se § 8.

### SCR / AdBlue

- **Tank (9 l) + pump + doseringsventil** demonteras. Tanken väger med vätska ~10 kg på rätt
  ställe (högt och bak) — vinst både i vikt och i viktfördelning.
- **NOx-sensorerna** sitter i avgassystemet. De kan lämnas kvar i downpipen (utan funktion) om
  du vill se standard ut vid besiktning av klassregler, eller tas bort.
- **Doseringsventilens** anslutning ska pluggas i avgassystemet — annars läcker det.
- Nedan: AdBlue-kylning/kylkrets beror på utförande; **kontrollera på din bil** innan du
  beställer delar.

---

## 5. Kalibreringen — vad som måste hänga ihop

Det här är inget man hex-editerar själv på en EDC17C64. Lämna filen till en kalibrerare som
jobbar med Bosch MEDC17/EDC17 dagligen, och **kräv att de redovisar punkterna nedan**.

**Måste bort:**

| Post | Varför |
|---|---|
| Regenereringsbegäran (aktiv + passiv) | Ska inte kunna starta utan filter |
| **Post-injection** | Oljeutspädning; bränsle som inte förbränns |
| Sotmodell (beräknad **och** uppmätt) | P2463 = "avvikelse mellan beräknad och faktisk sotmassa" — modellen måste avaktiveras, inte bara nollas |
| AdBlue-dosering + nivå/kvalitet/tryck-övervakning | Annars limp |
| LP-EGR- och HP-EGR-styrning | Ventilerna finns inte kvar |
| DTC-masker: P2002, P244A/B, P2463, NOx/SCR-serien | Ska inte rapporteras |

**Måste behållas eller justeras — det här är kvaliteten:**

| Post | Varför |
|---|---|
| **EGT-modellen (beräknad EGT)** | Skyddsstrategierna styrs av den. Ljuger den bränner du turbon |
| **Rökbegränsaren (smoke limiter)** | Utan DPF syns allt sot direkt; på bana betyder det också hög EGT |
| **Laddtrycksmål + VGT-karta** | Mottrycket föll 8–15 psi → laddtrycket måste målsättas om, annars **boost-overshoot och turbon övervarvar** |
| **Bränsle- och tändkurvor** | Mer luftflöde tillåter mer bränsle — men bara om EGT-marginalen finns |
| Railtryck, insprutningstider | Följer av ovanstående |

---

## 6. Verifiering — kriterier innan du litar på bygget

Kör två pass och läs av:

| Mätning | Godkänt |
|---|---|
| **EGT vid full last** | Ska ha **sjunkit** jämfört med före (lägre mottryck, ingen EGR-spädning) och ligga under den gräns du och kalibreraren satt |
| **Mottryck** | Nära noll / borta |
| **Regenereringar** | Inga. Ingen EGT-spik utan varvtalsändring |
| **Oljenivå + lukt** | Ingen stigning, ingen diesellukt = ingen utspädning |
| **Laddtryck mål vs faktiskt** | Följs åt; ingen översläng vid växling |
| **Felkoder** | Inga P-koder efter två pass (läs i både motor och gateway) |
| **Rök** | Ingen synlig svart dimma vid accelleration |

Logga per pass: EGT (alla fyra), laddtryck, IAT, oljetemp, bränsletryck, insprutningsmängd,
lambda. Se [can-id-lasning.md](can-id-lasning.md) om du vill ha egna sensorvärden i loggen.

---

## 7. Vad som INTE ger effekt (spara pengarna)

| Myten | Verkligheten |
|---|---|
| "Race-katalysator ger effekt på diesel" | Katalysatorn stryper inte på en diesel; DPF:n gjorde det |
| "Cold air intake" | Caddyn har redan kall luft; mer ljud, ingen effekt |
| "Chip-box som höjer railtrycket" | Höjer EGT utan att ge luft — sämsta möjliga på bana |
| "Större turbo först" | Utan kylning och EGT-marginal är det bara dyrare haveri |
| "Ta bort termostaten" | Motorn går kall → sämre smörjning och högre slitage |

---

## 8. Risker — de som faktiskt biter

| Risk | Detalj |
|---|---|
| **Boost-overshoot / turbo övervarv** | Vanligaste felet efter DPF-borttagning utan ommappning av VGT |
| **EGT-modell som ljuger** | Skyddsstrategierna slår inte i → turbon tar stryk |
| **Oljeutspädning** | Om post-injection inte tagits bort |
| **Limp mitt i pass** | AdBlue/NOx-fel som inte maskats, eller DPF-sensor som sitter kvar mot tomt rör |
| **Buller** | Banor har dB-gränser (ofta 95–100 dB). Race-downpipe kan fälla dig i mätningen även om effekten är laglig |
| **Klassregler** | En del klasser kräver att bilen ser standard ut eller att original ECU-box sitter kvar — läs reglementet **innan** du köper downpipe |
| **Återförsäljning** | Ett borttaget system ska upplysas om. Det är skillnad på att bygga en banbil och att sälja en bil som ser ut som en banbil |
| **Värdet på bilen** | En Caddy med borttagen efterbehandling är svårsåld som bruksbil — behåll originaldelarna |

Och den påminnelse som hör hit: **5-växlad MQ250 är specad 250 Nm** och bilen lämnar fabriken
med 225. Effektjakten tar slut i kopplingen långt innan den tar slut i motorn. Se
[caddy-2018-dfsf.md](caddy-2018-dfsf.md).

---

## 9. Var driftsäkerheten faktiskt sitter (rangordning)

1. **Kylning**: intercooler, oljekylare, luft till bromsarna. Inget av § 4–5 räddar en motor
   som går varm på varv tre.
2. **EGT-marginal**: mät, logga, håll igen. Dieselmotorn dör av värme, inte av varv.
3. **Olja**: rätt spec (VW 507.00), byt oftare än intervall, kolla oljenivå före varje pass.
4. **Bränsle**: filt och tryck; en diesel som tappar tryck under last går magert och hett.
5. **Motorns mekanik**: oljepumpsremmen och kamremmen (se bilfilen) — de är billiga jämfört med
   ett haveri, och de är kända svaga punkter på EA288.
6. **Bromsar och däck** — se bilfilen. Fortfarande viktigare än 20 hk.

---

## 10. Källor

- **VW:s Caddy-broschyr (2015–2020)** — teknisk tabell: 75/102/150 PS, 225/250/340 Nm,
  **AdBlue 9 l**, DPF standard, 5-vxl manuell på 75 PS
- **SSP 820433 "The EA288 Diesel Engine Family"** (VW:s eget material) — dubbel EGR-krets,
  LP-EGR efter DPF, kylvattenkyld laddluftkylare, DPF- och sotmodellens två värden
- Wikipedia: *List of Volkswagen Group diesel engines* (EA288: dual-loop EGR, Bosch CRS 2-20)
- Darkside Developments, EA288 tuning guide — HP-EGR mappas stängd, LP-EGR/DPF/kat ersätts
  med kit; turbo-uppgradering först när efterbehandlingen är borta
- Verkstadslitteratur om DPF-borttagning: mottrycksfall 8–15 psi, krav på om-mappning av
  VGT/bränsle/tändning, P2002/P244A/B vid hårdvara utan mapp, igensotning vid mapp utan
  hårdvarubyte, post-injection → oljeutspädning
- Felkodsdokumentation P2463 "deviation between calculated and actual soot mass" (EA288)

*Kalibreringen är hantverk. Lämna filen till någon som gör det dagligen och kräv att de
redovisar punkterna i § 5 — det är där din motor avgörs, inte i downpipen.*
