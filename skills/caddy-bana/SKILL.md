---
name: caddy-bana
description: "Johans bil: VW Caddy 2018 2.0 TDI DFSF (EA288/EDC17C64), MQ250 250 Nm, banbil: vrid, vikt, bromsar, fjädring, EGR/DPF/AdBlue. Använd när frågan gäller bilen, Caddyn, DFSF eller banbygge."
triggers: ["caddy", "dfsf", "mq250", "edc17", "banbil", "banbygge", "varvtid", "instrument cluster", "can address"]
allowed-tools: ["read_file", "grep", "shell", "list_dir"]
---

# caddy-bana

Bilen: **VW Caddy IV (2K), 2018, 2.0 TDI kod DFSF**, oregistrerad banbil i amatörklass.

## Fakta du inte behöver slå upp

| | |
|---|---|
| Motor | EA288, 1 968 cm³, 75 PS / **225 Nm** @ 1 200–2 300 varv |
| Styrdon | Bosch **EDC17C64** (delnr 04L906016GJ, verifiera med VCDS/diagnos) |
| Låda | **5-växlad MQ250 (0A4) — specad 250 Nm** |
| Efterbehandling | DPF **+ SCR/AdBlue 9 liter** |
| Bromsar | 288 × 25 fram, 272 × 10 bak · hjul 5×112, nav 57,1 |
| Plattform | PQ25, gateway **virtuell i BCM (J519)** |

## Tre regler som styr varje svar

1. **Vridtaket är lådan, inte motorn.** 250 Nm i en låda som får 225 från fabrik.
   - upp till ~280–300 Nm: originalkoppling fungerar, men byt lådolja oftare
   - 300–340 Nm: **uppgraderad koppling krävs**
   - 340 Nm eller mer: **byt låda** till 6-växlad MQ350 (specad 350 Nm)
   Föreslå aldrig 340 Nm "för att andra gör det".
2. **Behåll EGT-sensorerna (fyra) och EGT-modellen i mappen.** Skyddsstrategierna styrs av
   dem. Svetsa bosses i downpipen när DPF:en ersätts.
3. **Backup före varje skrivning.** ECU-fil med VIN i namnet, och foto av modulernas
   långa kodning innan en byte ändras.

## Vanliga moduladresser (svara direkt ur den här tabellen)

| Modul | VCDS-adress | CAN förfrågan/svar |
|---|---|---|
| Motor (EDC17C64) | 01 | 0x7E0 / 0x7E8 |
| ABS/ESP | 03 | 0x713 / 0x77D |
| Centralelektrik (BCM, här sitter gatewayn) | 09 | 0x70E / 0x778 |
| Airbag | 15 | 0x715 / 0x77F |
| **Instrumentkluster** | **17** | **0x714 / 0x77E** |
| Gateway (virtuell) | 19 | 0x710 / 0x77A |
| Servostyrning | 44 | 0x712 / 0x77C |
| Batterireglering (start/stopp) | 61 | 0x728 / 0x792 |

Vilka som är *installerade* i bilen: Auto-Scan eller 19 Gateway → installationslista. Hela
listan (40+ moduler): `docs/bil/caddy-obd-moduler.md` — men **läs den bara om du behöver en modul som
inte står ovan**; den är 311 rader och äter context.

## Läs rätt dokument innan du svarar i detalj

Alla ligger i `/Users/johan/Documents/hauhau-cli/docs/bil/`. Använd `read_file` — gissa aldrig.

| Frågan gäller | Fil |
|---|---|
| Bilens data, kända fel, service, byggordning | `docs/bil/caddy-2018-dfsf.md` |
| Vad som ger varvtid: kodning, vikt, diffbroms, fjädring, bromsar, kylning | `docs/bil/caddy-bana-optimering.md` |
| EGR/DPF/AdBlue bort: mekanik, kalibrering, verifiering, risker | `docs/bil/egr-dpf-adblue-bana.md` |
| Översikt och läsordning för allt | `docs/bil/index.md` |

## Snabba svar som ofta räcker

- **Diffbroms:** Quaife **QDF26R** passar 02J-B/02R/02S (MQ250) — kontrollera lådkod först.
- **Största varvtidsvinsterna i ordning:** vikt (1 450 → 1 150 kg), diffbroms, bromsar som
  håller ett pass, däck + camber, coilover (bladfjäder bak), kylning, mapp sist.
- **Kodning som ger körbarhet (inte effekt):** ESP av i ABS-modulen, hill hold av, TPMS av,
  start/stopp av, XDS om modulen erbjuder det.
- **Bankörning:** bullergräns 95–100 dB på banan, och klassreglementet (SBF/DMSB) begränsar
  ofta mer än lagen. Oregistrerad banbil = emissionskrav ej tillämpliga; registrerad = allt
  gäller.
- **AdBlue/DPF/EGR:** på en oregistrerad banbil är det lagligt och rätt (lägre EGT, inget
  mottryck, inga regenereringar). Post-injection måste bort samtidigt — annars oljeutspädning.
