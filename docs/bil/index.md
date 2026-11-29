# Index — Caddy 2018, banbil: dokumentationen

> Allt som skrivits om bilen, verktygen och banbygget, med läsordning.
> Mappen `docs/bil/` i repot. Uppdaterad 2026-11-29. Tolv dokument, en bil.

---

## Snabbkortet (det du behöver kunna utantill)

| | |
|---|---|
| Bil | Caddy IV (2K), **SAB/SAJ**-kaross, PQ25-plattform, 2015–2020 |
| Motor | **2.0 TDI EA288, kod DFSF**, 1 968 cm³, **75 PS / 225 Nm** |
| Styrdon | **Bosch EDC17C64** (delnr 04L906016GJ ⚠️ verifiera) |
| Låda | **5-växlad MQ250 (0A4)**, **specad 250 Nm** ← din verkliga flaskhals |
| Efterbehandling | DPF **+ SCR/AdBlue 9 l** |
| Bromsar | 288 × 25 fram, 272 × 10 bak |
| Hjul | 5×112, navhål 57,1 |
| Banans tak | ~130–150 hk / 280–300 Nm utan att byta låda |

---

## Läsordning — tre vägar

### A. "Vad är det här för bil?" (börja här)

```
1. caddy-2018-dfsf.md          ← bilen: fakta, svaga punkter, service, byggordning
2. caddy-obd-moduler.md        ← modulerna: adresser och CAN-ID:n
3. can-id-lasning.md           ← hur du ser vad bilen säger på bussen
```

### B. "Den ska gå bättre på bana"

```
1. caddy-bana-optimering.md    ← allt som ger varvtid, i prioritetsordning
2. egr-dpf-adblue-bana.md      ← efterbehandlingen bort (mekanik + kalibrering)
3. vw-obd-ecu-flash.md         ← verktygen som flashar, OBD vs bench vs boot
4. caddy-2018-dfsf.md § 9      ← återkoppling: byggordningen
```

### C. "Verktyg och diagnos"

```
1. xtool-d8w.md                        ← är D8W rätt verktyg? (pris, myter, gränser)
2. xtool-d8w-caddy-guide.md            ← så använder du den, steg för steg
3. xtool-d8w-caddy-fordjupning.md      ← vad den faktiskt når på PQ25 + testprotokoll
4. security-codes-identifiera.md       ← inloggningar, seed/key, var gränsen går
5. digiprog-3.md                       ← (sidospår) mätarställning/EEPROM-verktyg
```

---

## Filerna, en rad var

| Fil | Vad den svarar på |
|---|---|
| **[caddy-2018-dfsf.md](caddy-2018-dfsf.md)** | Vad sitter i bilen, vad går sönder, vad servas, i vilken ordning bygger man? |
| **[caddy-bana-optimering.md](caddy-bana-optimering.md)** | Vad ger varvtid — kodning, vikt, diffbroms, fjädring, bromsar, kylning, mapp |
| **[caddy-obd-moduler.md](caddy-obd-moduler.md)** | Vilka moduler finns, vilken adress, vilket CAN-ID, vilka DIDs |
| **[can-id-lasning.md](can-id-lasning.md)** | Hur läser jag CAN-trafik — och varför syns inget i OBD-uttaget? |
| **[egr-dpf-adblue-bana.md](egr-dpf-adblue-bana.md)** | Hur tar jag bort EGR/DPF/AdBlue utan att förstöra motorn? |
| **[vw-obd-ecu-flash.md](vw-obd-ecu-flash.md)** | Vilket verktyg flashar VW-ECU, och vad kräver bänk/boot? |
| **[security-codes-identifiera.md](security-codes-identifiera.md)** | Vad är en "security code", hur loggas den, vad får man inte göra |
| **[xtool-d8w.md](xtool-d8w.md)** | Är XTOOL D8W värd pengarna? (källkonflikterna står kvar) |
| **[xtool-d8w-caddy-guide.md](xtool-d8w-caddy-guide.md)** | Bruksanvisning för din bil + prestandalistan (§ 13) |
| **[xtool-d8w-caddy-fordjupning.md](xtool-d8w-caddy-fordjupning.md)** | Vad verktyget når på PQ25 + 45-minuters testprotokoll |
| **[digiprog-3.md](digiprog-3.md)** | Digiprog 3: mätarställning/EEPROM, adaptrar, klonmarknad, juridik |
| **[diy-ecu-scanner.md](diy-ecu-scanner.md)** | ⚠️ Skiss för egen CAN-läsare — metodik i sex steg, **inga verifierade detaljer** |

---

## Slå upp efter fråga

| Du undrar | Läs |
|---|---|
| Hur mycket vrid tål lådan? | caddy-2018-dfsf § 4 — **250 Nm**, fabriken ger 225 |
| Vilken ECU sitter i bilen? | caddy-2018-dfsf § 3 — EDC17C64 |
| Hur stänger jag av ESP/start-stopp? | caddy-bana-optimering § 1 + xtool-guide § 13 |
| Vad ger mest varvtid per krona? | caddy-bana-optimering § 0 — vikt, däck, bromsar, **diffbroms** |
| Finns diffbroms till min låda? | caddy-bana-optimering § 3 — Quaife **QDF26R** (02S/02R) ⚠️ kolla lådkod |
| Vilken adress har instrumentklustret? | caddy-obd-moduler — **17**, `0x714/0x77E` |
| Varför ser jag ingen trafik i OBD-uttaget? | can-id-lasning § 0 — **VW:s gateway filtrerar** |
| Hur hittar jag hjulhastigheten på bussen? | can-id-lasning § 6 — **0x1A0**, ~21,98 impulser/km |
| Vilka inloggningskoder behöver jag? | security-codes-identifiera + xtool-guide § 7 — **20103** och **40168** |
| Kan D8W mappa bilen? | xtool-d8w § 1 — **nej** (`Online Programming: N`) |
| Kan D8W programmera nycklar? | xtool-d8w § 7 — **nej**, det är X100-serien |
| Når D8W kanaladaptioner på PQ25? | xtool-fordjupning § 4 **test 6** — det är hela frågan |
| Vad måste jag behålla när DPF:en ryker? | egr-dpf-adblue-bana § 1 — **EGT-sensorerna**, fyra stycken |
| Är DPF/EGR-bort lagligt? | egr-dpf-adblue-bana § 0 + caddy-bana-optimering § 8 — **oregistrerad banbil: ja** |
| Vilket verktyg ska jag köpa först? | xtool-fordjupning § 7 — arbetsfördelning |

---

## Vad som är verifierat och vad som inte är det

Dokumenten använder två markeringar genomgående:

- **✅** = belagt i flera oberoende källor (VW:s egen broschyr, SSP 820433, delkataloger, ISO).
- **⚠️** = rimligt men **måste bekräftas på din bil** — PR-koder, VCDS, modulrevision.

Det finns tre saker jag medvetet lämnat osäkra, och de står i klartext i respektive fil:

1. **Styrdonets delnummer** (04L906016GJ) kommer från en tuningverkstads uppgift.
2. **AdBlue 9 l på 75 PS** — rättat i efterhand mot VW:s broschyr; tidigare antagande var "DPF
   only".
3. **D8W:s faktiska djup på PQ25** — går inte att läsa sig till, måste testas (§ 4).

---

## Tre beslut som dokumenten driver mot

| Beslut | Underlag |
|---|---|
| **Behåll toppvrid ≤ 300 Nm** (eller byt låda) | MQ250 är specad 250 Nm |
| **Behåll EGT-sensorerna** och EGT-modellen i mappen | Skyddsstrategierna styrs av dem |
| **Köp VCDS om du ska koda mycket** — D8W om du ska felsöka allt möjligt | Kanaladaptionen på PQ25 är osäker |

---

## Nästa steg som faktiskt betyder något

1. Läs ut **PR-koderna** (serviceboken / reservhjulsbrunnen) och skriv ned dem.
2. Läs **styrdonets HW/SW** med valfritt verktyg — bekräfta EDC17C64.
3. Mät **framskivans diameter** och kontrollera **bakvagnen** (bladfjäder).
4. Bestäm klass och läs **reglementet** — effekt/vikt, buller, krav på original ECU-box.
5. Först då: beställ delar.

*Allt i den här mappen är skrivet för en oregistrerad banbil. Kör du bilen på väg gäller andra
regler — det står i varje fil där det är relevant.*
