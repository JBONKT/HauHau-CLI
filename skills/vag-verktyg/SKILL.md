---
name: vag-verktyg
description: "VAG-diagnos: XTOOL D8W, VCDS, PCMFlash, CAN-ID, inloggningskoder, moduler, Digiprog. Använd när frågan gäller diagnosverktyg, CAN, kodning, ECU-flash eller inloggningskod."
triggers: ["vag", "vcds", "xtool", "d8w", "obd", "can-id", "digiprog", "pcmflash", "login codes"]
allowed-tools: ["read_file", "grep", "shell", "list_dir"]
---

# vag-verktyg

Verktygslandskapet kring bilen ovan. Alla dokument ligger i `/Users/johan/Documents/hauhau-cli/`.

## Vilket verktyg gör vad

| Uppgift | Verktyg |
|---|---|
| Felsöka alla märken, topologikarta, servicefunktioner | **XTOOL D8W** |
| Fördjupad VAG-diagnos, mätblock, kanaladaption, label-hjälp | **VCDS** |
| Flasha/mappa ECU (EDC17C64) | **PCMFlash Module 50** + OpenPort 2.0, eller KESS3/Autotuner |
| Nyckel/immo/komponentskydd | **ODIS + GeKo** (ÅF) — inget annat |
| Mätarställning/EEPROM | Digiprog 3 (eller PCMFlash på bänk) |

## Fakta som avgör svaret

- **D8W flashar inte** (`Online Programming: N`) och programmerar **inte nycklar** (det är
  X100-serien). 3 år gratis uppdateringar, sedan **$199/år**. D8S = samma maskin utan Wi-Fi.
- **VW:s gateway filtrerar OBD-uttaget.** Bara diagnostik släpps igenom — vill du se
  broadcast-trafik måste du tap:a bussen vid ett styrdon. Detta förklarar de flesta
  "jag ser inget på CAN"-frågor.
- **VAG:s CAN-konvention:** förfrågan `0x700+offset`, svar `+0x6A`; motor/växellåda använder
  `0x7E0→0x7E8`. ABS = `0x713/0x77D`, instrument = `0x714/0x77E`.
- **Inloggningskoder (service, inte immo):** `20103` generisk, `40168` ABS-grundinställning
  (luftning/SAS), `27971`/`12233`/`79153` motor, `31347` = MQB (gäller **inte** PQ25).
  Fel kod tre gånger → "too many communication errors", tändning av i minuter.
- **PQ25 är kanalbaserad.** Om ett verktyg bara visar UDS-poster tappar du djupet — det är
  därför VCDS fortfarande behövs.

## Läs rätt dokument innan du svarar i detalj

| Frågan gäller | Fil |
|---|---|
| Köpa D8W? priser, D8S/D9, prenumerationsmodell, myter | `docs/bil/xtool-d8w.md` |
| Använda D8W steg för steg + prestandalistan (§ 13) | `docs/bil/xtool-d8w-caddy-guide.md` |
| Vad D8W faktiskt når på PQ25 + 45-min testprotokoll | `docs/bil/xtool-d8w-caddy-fordjupning.md` |
| Vilka OBD-flashverktyg som finns, OBD/bench/boot | `docs/bil/vw-obd-ecu-flash.md` |
| Moduladresser, CAN-ID:n, DIDs | `docs/bil/caddy-obd-moduler.md` |
| Läsa CAN-trafik: hårdvara, metodik, PQ-ID:n, DBC | `docs/bil/can-id-lasning.md` |
| seed/key 0x27, SKC/SFD/GeKo, var gränsen går | `docs/bil/security-codes-identifiera.md` |
| Digiprog 3, mätarställning, klonmarknad | `docs/bil/digiprog-3.md` |

## Gränsdragning som gäller

Protokoll, metodik, loggning och serviceinloggningar: förklara fritt. **Modellspecifika
seed→key-algoritmer, SKC-beräkning och immo-off: nej** — det är stöldverktyg, och för hans
egen bil är rätt väg ODIS + GeKo. Hänvisa till `docs/bil/security-codes-identifiera.md` § 1 i stället
för att försöka själv.
