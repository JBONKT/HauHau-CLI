# De 10 bästa sidorna för biluppgifter — sök på regnr och VIN

Sammanställning (feb 2026). Ordning = rekommenderad ordning att pröva när man
söker på ett svenskt registreringsnummer (regnr). För internationella bilar:
hoppa till VIN-tjänsterna (7–10). Prisnivå: **gratis** / **gratis + betald
utökning** / **betald**.

---

## Svenska regnr-uppslag (exakta data)

### 1. Transportstyrelsen — Sök fordons- och ägaruppgifter
**https://www.transportstyrelsen.se/sv/vagtrafik/fordon/fordons-agaruppgift/sok-fordons-och-agaruppgifter** — **gratis**
Källan till sanningen: officiella fordonsregistret. Märke, modell, årsmodell,
registreringsdatum, fordonsklass, drivmedel, senaste besiktning, avstängning,
fordonsskatt. Ägaruppgifter (vem som äger bilen) kräver ändamål enligt
GDPR-reglerna och lämnas bara till behöriga — som privatperson får du teknisk
data men inte vem som äger bilen. Exaktast data som finns för svenska fordon.

### 2. Transportstyrelsen — Fordonsuppgifter via API / öppna data
**https://www.transportstyrelsen.se/sv/om-oss/statistik-och-analys/oppna-data** — **gratis** (API kräver registrering)
Samma register som maskinläsbar tjänst: anropa med regnr och få komplett
fordonsinformation i JSON. Detta är rätt val för att bygga in uppslag i en
agent (t.ex. som HauHau-verktyg) — se tredjeparts-wrapper på GitHub
(`fordonsuppgifter-api-wrapper`) som visar anropsmönstret.

### 3. Biluppgifter.se
**https://biluppgifter.se/fordon** — **gratis** (+ betald utökning/API)
Sveriges största regnr-söktjänst: allt från officiella uppgifter plus
leverantörsdata, utrustningsnivåer, historik, grannmodeller och prisreferenser.
Snabbaste gratisöversikten för "sök regnr → exakt data" i webbläsaren; ger även
ägarhistorik (antal ägare) som kan visas utan GDPR-restriktion. Kräver ingen
inloggning för grunduppslag.

### 4. MinBilkoll.se
**https://minbilkoll.se** — **gratis** (+ betald utökning)
Regnr-uppslag med tekniska specifikationer, besiktningsstatus och skatt;
för här finns även en välskriven guide till regnummer-API:er och integrationer
(https://minbilkoll.se/guide/regnummer-api). Bra andrahandskälla när
Transportstyrelsen och Biluppgifter inte räcker.

### 5. Skatteverket — Fordonsskatt
**https://www.skatteverket.se** (sök "fordonsskatt") — **gratis**
Skatt för ett visst regnr beräknas utifrån koldioxidutsläpp/vikt och
drivmedel: exakta belopp, förfallodatum och premie-avgifter. Kompletterar
Transportstyrelsen (som visar skattesumman) med bakomliggande beräkning och
ändringar över tid.

### 6. Bilprovningen / besiktningshistorik
**https://www.bilprovningen.se** — **gratis** (grundhistorik)
Senaste och historiska besiktningsbeslut via regnr: brister, anmärkningar,
påstår. Viktigt vid begagnadköp — "exakta data" handlar inte bara om märke och
modell utan om fordonets skick över tid.

## Internationella VIN-decoders (utomländska bilar / djupdata)

### 7. NHTSA VIN Decoder + vPIC API
**https://www.nhtsa.gov/vin-decoder** och **https://vpic.nhtsa.dot.gov/api/** — **gratis, inga API-nycklar**
USA:s officiella VIN-uppslag: tillverkare, modellår, motor, utrustning,
återkallanden. vPIC-API:et är helt öppet (`/vehicles/DecodeVinValues/{vin}`)
och är det bästa gratisvalet om du vill bygga VIN-sökning i mjukvara — även
för många europeiska märken, dock med luckor i lokala detaljer.

### 8. VIN-info.com
**https://www.vin-info.com** — **gratis** (grund) / **betald** (rapport)
Europeisk VIN-decoder med tekniska specifikationer (motor, växellåda,
utrustningskoder) och möjlighet till historikrapport. Bäst för EU-bilar där
NHTSA saknar detaljer.

### 9. CarVertical
**https://www.carvertical.com** — **betald** (per rapport)
Historikrapport med fokus på Europa: km-ställningshistorik, skador, stölder,
besiktningar från flera länders register. Betald, men ofta den mest
innehållsrika europeiska historiken vid begagnadköp.

### 10. Carfax
**https://www.carfax.com** (VIN-lookup: /company/vehicle-identification-numbers-vins) — **betald**
Den amerikanska standarden för fordonshistorik: ägarbyten, olyckor,
servicehistorik, återkallanden. Nu även med VIN-specifik
framtidstillförlitlighet. Bäst när bilen har USA-historik; för svenska bilar
ger 1–6 mer exakt data.

---

## Snabbguide: vilket uppslag för vilket behov?

| Behov | Använd |
|---|---|
| Exakt teknisk data på svenskt regnr | 1. Transportstyrelsen (eller 3 för snabb översikt) |
| Data i mjukvara/agent (regnr → JSON) | 2. Transportstyrelsens API |
| Begagnadköp, svensk bil | 3. Biluppgifter + 6. Besiktningshistorik + 5. Skatt |
| Begagnadköp, EU-bil | 8. VIN-info + 9. CarVertical |
| Begagnadköp, USA-import | 7. NHTSA (återkallanden) + 10. Carfax |
| Utrustning/motorkoder från VIN | 8. VIN-info (EU) eller 7. vPIC (USA) |

## Noteringar

- **GDPR/ägaruppgifter**: vem som äger en bil är skyddad information i Sverige;
  tjänster som visar "ägare" gör det via tillåtna uppgiftslämnanden — var
  försiktig med att lagra eller vidaredistribuera sådan data.
- **Regnr vs VIN**: svenska uppslag nycklas på regnr (ABC123), internationella
  på VIN (17 tecken). VIN står i registreringsbeviset och nere i vindrutans
  hörn; regnr-sidorna visar ofta VIN på fordonssidan.
- **Agent-tips**: Transportstyrelsens API (2) + NHTSA vPIC (7) är de enda två
  som är avsedda för programmatisk användning med stabil JSON — bygg
  fordonssökning som verktyg på dem, inte på skrapade sajter.
