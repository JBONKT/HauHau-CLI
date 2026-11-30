# Alla moduler en Caddy kan ha — adresser, CAN-ID:n och DIDs

> Sammanställt 2026-11-29 för Caddy IV (2K, PQ25, 2015–2020). Tabellerna bygger på VAG:s
> egen adressindelning (VCDS/ODIS) och en **ODIS-extraherad lista över UDS-CAN-ID:n**
> (ConnorHowell/vag-uds-ids). ⚠️ = verifiera på din bil; adresser och ID:n skiljer mellan
> modulrevisioner.
>
> Följeslagare: [can-id-lasning.md](can-id-lasning.md) (hur du sniffar),
> [caddy-2018-dfsf.md](caddy-2018-dfsf.md) (bilen).

---

## 0. Det viktiga först

- **Adressen** (01, 03, 09, 17, 19 …) är VAG:s **diagnostiska adress**, samma som du slår in i
  VCDS med "Direct Entry".
- **CAN-ID:t** är vad som faktiskt ligger på bussen. VAG:s konvention:

```
Förfrågan (testare → modul):   0x700 + offset
Svar      (modul → testare):   0x700 + offset + 0x6A        ← +106 decimalt

Undantag: motor/växellåda som använder den lagstadgade OBD-serien
          0x7E0–0x7E7  →  0x7E8–0x7EF
```

Exempel: ABS = förfrågan **0x713**, svar **0x77D**. Instrument = **0x714 / 0x77E**.
Motor = **0x7E0 / 0x7E8**.

- **Din bil har inte alla moduler.** Listan är vad som *kan* finnas; vilka som sitter i din bil
  ser du i gatewayns installationslista (§ 1).
- **PQ25 har en virtuell gateway**: på de flesta PQ25-bilar är gatewayn **inbyggd i BCM:en
  (J519)**, inte en egen box. Adress 19 finns kvar som diagnostisk adress, men det fysiska
  styrdonet är BCM:en.

---

## 1. Få fram exakt lista på DIN bil

**Väg 1 — VCDS (enklast):**

```
Auto-Scan  →  ger alla installerade moduler med adress, delnummer och felkoder
19 CAN Gateway → Installation List  →  visar vilka adresser som är kodade som installerade
```

**Väg 2 — UDS-scan (utan VCDS, med eget interface):** skicka `3E 00` (TesterPresent) till varje
ID i intervallet och se vem som svarar `7E 00`. Det är den metod som rekommenderas i
car-hacking-kretsar för att hitta modulernas ID:n.

```python
import can, isotp

def probe(bus, req_id: int, timeout=0.05) -> bool:
    """True om någon svarar på TesterPresent på req_id."""
    tp = isotp.socket(timeout=timeout)
    try:
        tp.bind(bus, rxid=req_id + 0x6A, txid=req_id)
        tp.send(bytes([0x3E, 0x00]))
        ans = tp.recv()
        return bool(ans) and ans[0] == 0x7E
    except Exception:
        return False
    finally:
        tp.close()

bus = can.Bus(interface="socketcan", channel="can0")
found = [hex(i) for i in range(0x700, 0x800) if probe(bus, i)]
print("svarar:", found)
```

---

## 2. Moduler som realistiskt sitter i en Caddy IV

| Adress | Modul | J-nr | Förfrågan | Svar | Buss | Not för Caddy |
|---|---|---|---|---|---|---|
| **01** | Motorstyrdon | J623 | `0x7E0` | `0x7E8` | Drivline | **EDC17C64** (DFSF) |
| 02 | Växellåda (automat) | J217 | `0x7E1` | `0x7E9` | Drivline | **Saknas** — 5-växlad manuell |
| **03** | ABS / ESP | J104 | `0x713` | `0x77D` | Drivline | **Bosch ESP 9.0i** ⚠️ |
| 04 | Rattvinkelgivare | — | `0x751` | `0x7BB` | Drivline | Ofta integrerad i 03/44 |
| 05 | Access/Start (Kessy) | J518 | `0x732` | `0x79C` | Komfort | Endast nyckellös start |
| 08 | Klimat / AC | J301 | `0x746` | `0x7B0` | Komfort | Manuell eller Climatronic |
| **09** | Centralelektrik (**BCM**) | **J519** | `0x70E` | `0x778` | Komfort | Här sitter den virtuella gatewayn |
| 10 | Parkeringsassistans | J446 | `0x70A` | `0x774` | Komfort | Tillval |
| **15** | Airbag | J234 | `0x715` | `0x77F` | Drivline | — |
| 16 | Rattstångselektronik | J527 | `0x70C` | `0x776` | Komfort | Farthållare, spak, rattknappar |
| **17** | Instrumentkluster | J285 | `0x714` | `0x77E` | Kluster | Mätarställning + immo-data |
| 18 | Extra värmare | J364 | `0x76A` | `0x7D4` | Komfort | Webasto/Eberspächer — **vanlig på diesel-Caddy** |
| **19** | CAN-gateway | J533 | `0x710` | `0x77A` | — | **Virtuell i J519** på PQ25 |
| 25 | Immobilizer | J362 | `0x711` | `0x77B` | — | Ofta integrerad i 17 |
| 42 | Dörrelektronik, förarsida | J386 | `0x74A` | `0x7B4` | Komfort | — |
| 44 | Servostyrning (el) | J500 | `0x712` | `0x77C` | — | Elektrisk, ingen vätska |
| 46 | Centrallås / komfort | J393 | `0x70D` | `0x777` | Komfort | — |
| 52 | Dörrelektronik, passagerarsida | J387 | `0x74B` | `0x7B5` | Komfort | — |
| 53 | Elektrisk parkeringsbroms | J540 | `0x752` | `0x7BC` | — | **Saknas** (manuell handbroms) |
| 55 | Höjdreglering strålkastare | J431 | `0x754` | `0x7BE` | — | Xenon/tillval |
| 56 | Radio | — | `0x718` | `0x782` | Infotainment | — |
| **5F** | Informationselektronik | J794 | `0x773` | `0x7DD` | Infotainment | Composition Media/Discover |
| **61** | Batterireglering | J840 | `0x728` | `0x792` | — | **Start/stopp + smart generator** |
| 65 | Däcktryckskontroll | J502 | `0x70B` | `0x775` | — | Indirekt via ABS |
| 69 | Släpvagnsfunktion | J345 | `0x747` | `0x7B1` | Komfort | Tillval, dragkrok |
| 6C | Backkamera | — ⚠️ | `0x769` | `0x7D3` | Infotainment | Tillval |
| 3C | Filbytesassistans | — ⚠️ | `0x74E` | `0x7B8` | Extended | Sällsynt på Caddy |
| 22 | Fyrhjulsdrift (4Motion) | J492 | `0x70F`/`0x71D` | `0x779`/`0x787` | Drivline | Endast 4Motion |
| — | **AdBlue/SCR-modul** | — | `0x72A` | `0x794` | Drivline | **Din bil har SCR** (se egr-dpf-adblue-bana.md) |
| — | **Skjutdörrar** (vänster/höger) | — | `0x733` / `0x734` | `0x79D` / `0x79E` | Komfort | **Caddy Kombi/Maxi** |
| — | Batterienergimodul | — | `0x7E5` | `0x7ED` | — | Start/stopp-system |
| — | Ljudaktuator (Soundaktor) | — | `0x71C` | `0x786` | — | Inte på Caddy ⚠️ |

---

## 3. Övriga VAG-adresser som kan dyka upp (om du lånar/skruvar annat)

| Adress | Modul | Förfrågan | Svar |
|---|---|---|---|
| 11 | Motorstyrdon II | `0x7E2` | `0x7EA` |
| 12 | Koppling | — | — |
| 13 | Adaptiv farthållare | `0x757` | `0x7C1` |
| 14 | Elektronisk fjädring | `0x772` | `0x7DC` |
| 20 | Helljusassistans | `0x730`/`0x748` | `0x79A`/`0x7B2` |
| 26 | El-taklucka | `0x72D` | `0x797` |
| 29 | Ljus vänster ⚠️ | — | — |
| 34 | Nivåreglering / luftfjädring | `0x755` | `0x7BF` |
| 35 | Centrallås (äldre) | `0x71E` | `0x788` |
| 36 | Förarstol (el) | `0x74C` | `0x7B6` |
| 37 | Navigation | `0x76C` | `0x7D6` |
| 3B | Sensorelektronik | `0x721` | `0x78B` |
| 47 | Ljudsystem | `0x76F` | `0x7D9` |
| 54 | Baklucka / deck lid | `0x723` | `0x78D` |
| 6D | Baklucka/klaff ⚠️ | `0x723` | `0x78D` |
| 75 | Telematik | `0x767` | `0x7D1` |
| 76 | Parkeringsassistans II | `0x70A` | `0x774` |
| 77 | Telefon | `0x76B` | `0x7D5` |
| 78 | Klimat bak | `0x71A` | `0x784` |
| 7D | Bränslevärmare | `0x76A` | `0x7D4` |
| 8C | Elmotor (elbil) | `0x7E6` | `0x7EE` |
| 82 | Head-up-display | `0x71B` | `0x785` |
| A5 | Frontkamera | `0x74F` | `0x7B9` |
| A9 | Ljudaktuator | `0x71C` | `0x786` |
| — | Rattlås (el) | `0x731` | `0x79B` |
| — | Aktiv styrning | `0x716` | `0x780` |
| — | Växelväljarmodul | `0x753` | `0x7BD` |
| — | Bildprocessor | `0x758` | `0x7C2` |
| — | Fönsterhiss/armstöd ⚠️ | `0x739` | `0x7A3` |
| — | Multikonturstolar (4 st) | `0x735`–`0x738` | `0x79F`–`0x7A2` |
| — | Bilbarnstolsspännare fram | `0x75E`/`0x75F` | `0x7C8`/`0x7C9` |
| — | Positionsbestämning | `0x750` | `0x7BA` |
| — | Onboard-kamera | `0x726` | `0x790` |
| — | Night vision | `0x727` | `0x791` |
| — | Taxameter | `0x771` | `0x7DB` |
| — | Mediaspelare 1 / 3 | `0x770` / `0x76E` | `0x7DA` / `0x7D8` |
| — | Specialfunktion 1 / 2 | `0x72C` / `0x72B` | `0x796` / `0x795` |

---

## 4. Komplett ID-tabell (ODIS-extraherad, sorterad på förfrågan)

| Förfrågan | Svar | Component (ODIS-namn) |
|---|---|---|
| `0x70A` | `0x774` | `ParkiAssis` / `ParkiAssis2` |
| `0x70B` | `0x775` | `TirePressMonit1` |
| `0x70C` | `0x776` | `SteerColumElect` |
| `0x70D` | `0x777` | `CentrModulComfoSyste` |
| `0x70E` | `0x778` | `CentrElect` (BCM) |
| `0x70F` / `0x71D` | `0x779` / `0x787` | `AllWheelContr` |
| `0x710` | `0x77A` | `Gatew` |
| `0x711` | `0x77B` | `Immob` |
| `0x712` | `0x77C` | `SteerAssis` |
| `0x713` | `0x77D` | `Brake1` (ABS/ESP) |
| `0x714` | `0x77E` | `DashBoard` |
| `0x715` | `0x77F` | `Airba` |
| `0x716` | `0x780` | `ActivSteer` / `DashBoardDisplUnit` |
| `0x718` | `0x782` | `Radio` |
| `0x719` | `0x783` | `AirCondiCompr` |
| `0x71A` | `0x784` | `ClimaContrUnitRear` |
| `0x71B` | `0x785` | `HeadUpDispl` |
| `0x71C` | `0x786` | `ActuaForStrucBorneSound` |
| `0x71E` | `0x788` | `LockElect` |
| `0x71F` / `0x720` | `0x789` / `0x78A` | `WheelBrakeRearLeft` / `Right` |
| `0x721` | `0x78B` | `SensoElect` |
| `0x723` | `0x78D` | `DeckLidContrUnit` |
| `0x726` | `0x790` | `OnBoardCamer` |
| `0x727` | `0x791` | `NightVisio` |
| `0x728` | `0x792` | `BatteRegul` |
| `0x72A` | `0x794` | `ReducContrModul` (SCR/AdBlue) |
| `0x72B` | `0x795` | `SpeciFunct2` |
| `0x72C` | `0x796` | `SpeciFunct` |
| `0x72D` | `0x797` | `ElectRoofContr` |
| `0x72E` | `0x798` | `AssemMount` |
| `0x730` / `0x748` | `0x79A` / `0x7B2` | `HighBeamAssis` |
| `0x731` | `0x79B` | `SteerColumLocki` |
| `0x732` | `0x79C` | `Kessy` / `AccesStartInter` |
| `0x733` / `0x734` | `0x79D` / `0x79E` | `SlidiDoorLeft` / `Right` |
| `0x735`–`0x738` | `0x79F`–`0x7A2` | `MultiContoSeat…` (4 varianter) |
| `0x739` | `0x7A3` | `Armre` |
| `0x73C` | `0x7A6` | `AuxilDisplContrUnit` |
| `0x73D` | `0x7A7` | `ElectRoofContr2` |
| `0x73E` | `0x7A8` | `DoorElectRearDriveSide` |
| `0x745` | `0x7AF` | `CentrModulComfoSyste2` |
| `0x746` | `0x7B0` | `AirCondi` |
| `0x747` | `0x7B1` | `TrailFunct` |
| `0x749` | `0x7B3` | `InfotInter` |
| `0x74A` / `0x74B` | `0x7B4` / `0x7B5` | `DoorElectDriveSide` / `PasseSide` |
| `0x74C` / `0x74D` | `0x7B6` / `0x7B7` | `SeatAdjusDriveSide` / `PasseSide` |
| `0x74E` | `0x7B8` | `LaneChangAssis` |
| `0x74F` | `0x7B9` | `FrontSensoDriveAssisSyste` |
| `0x750` | `0x7BA` | `VehicPositDetec` |
| `0x751` | `0x7BB` | `SteerAngleSende` |
| `0x752` | `0x7BC` | `ParkiBrake` |
| `0x753` | `0x7BD` | `GearShiftContrModul` |
| `0x754` | `0x7BE` | `HeadlRegul` |
| `0x755` | `0x7BF` | `RideContrSyste` |
| `0x756` | `0x7C0` | `AdaptCruisContr2` |
| `0x757` | `0x7C1` | `AdaptCruisContr` |
| `0x758` | `0x7C2` | `ImageProceElect` |
| `0x75E` / `0x75F` | `0x7C8` / `0x7C9` | `PreteFrontLeft` / `Right` |
| `0x763` | `0x7CD` | `MicroContrUnit` |
| `0x765` | `0x7CF` | `BatteCharg` |
| `0x767` | `0x7D1` | `Telem` |
| `0x769` | `0x7D3` | `CamerSysteRearView` |
| `0x76A` | `0x7D4` | `AuxilParkiHeate` |
| `0x76B` | `0x7D5` | `Telep` / `ExterCommuInter` |
| `0x76C` | `0x7D6` | `Navig` |
| `0x76D` | `0x7D7` | `TVTuner` |
| `0x76E` | `0x7D8` | `MediaPlayePosit3` |
| `0x76F` | `0x7D9` | `SoundSyste` |
| `0x770` | `0x7DA` | `MediaPlayePosit1` |
| `0x771` | `0x7DB` | `Tacho` (taxameter) |
| `0x772` | `0x7DC` | `WheelDampeElect` |
| `0x773` | `0x7DD` | `InforContrUnit1` |
| `0x7E0` | `0x7E8` | `EnginContrModul1` |
| `0x7E1` | `0x7E9` | `TransContrModul` |
| `0x7E2` | `0x7EA` | `EnginContrModul2` |
| `0x7E5` | `0x7ED` | `BatteEnergContrModul` |
| `0x7E6` | `0x7EE` | `DriveMotorContrModul` |

---

## 5. DIDs — läs identiteten på varje modul

Med UDS-tjänst `0x22` (Read Data By Identifier). Standardiserade identifierare:

| DID | Innehåll |
|---|---|
| `F186` | Hårdvarunummer |
| `F187` | Programvaruversion |
| `F18C` | ECU-serienummer |
| `F190` | **VIN** |
| `F180` | Boot-programvarans ID |
| `F181`/`F182` | Applikationsprogram-ID / version |
| `F184` | Applikationsdata-fingerprint (CVN) |
| `F185` | ECU:ns installationsdatum |

⚠️ Exakt mappning skiljer något mellan tillverkare och källor — läs dem och se vad som kommer
ut; ett VIN är 17 tecken och känns igen direkt.

```bash
# exempel: läs VIN från motorstyrdonet
# 22 F1 90  →  svar 62 F1 90 <17 tecken ASCII>
```

Praktiska tjänster för att kartlägga en okänd modul:

| Tjänst | Vad den ger |
|---|---|
| `10 03` | Extended session (krävs för mycket) |
| `3E 00` | TesterPresent — "lever du?" (används för att hitta ID:n) |
| `22 F187` | Programvaruversion |
| `22 F190` | VIN |
| `19 02` | Läs felkoder (DTC + statusbyte) |
| `14` | Rensa felkoder |
| `22 F19E`/`F19F` | VAG-specifika tilläggsuppgifter ⚠️ |

---

## 6. Så verifierar du en okänd adress/ID på din bil

1. **Probe:a** `0x700–0x7FF` med `3E 00` (§ 1) → lista på svarande moduler.
2. Läs `F187` och `F190` på varje → du får version + VIN, och kan se om det är bilens egna.
3. Läs felkoder med `19 02` → felkodstypen avslöjar modultyp (t.ex. spänningsfel vs
   kommunikationsfel).
4. Jämför med **VCDS Auto-Scan** — där får du namnet gratis.
5. Skriv ned allt i en egen tabell. Nästa gång tar det två minuter.

---

## 7. Varför du bara ser en bråkdel i OBD-uttaget

Gatewayn släpper bara igenom diagnostik. Det betyder att **ID-tabellen ovan är precis vad du
kan nå via OBD-uttaget** — men broadcast-trafiken (hjulhastighet, varvtal, dörrstatus) syns
inte där. Se [can-id-lasning.md](can-id-lasning.md) § 0 för hur du tap:ar bussen i stället.

---

## 8. Källor

- **ConnorHowell/vag-uds-ids** (GitHub) — UDS-CAN-ID:n extraherade ur **ODIS**, med
  request/response-par; källan till § 4
- **Ross-Tech VCDS** — adressindelningen (01–9F), "Direct Entry", gatewayns
  **Installation List**, Auto-Scan
- **VCDS-manualen** (Ross-Tech) — adresserna motsvarar styrdonsnumren i VW:s
  reparationshandböcker för VAG 1551/1552
- **polo.blue** (PQ25-specifik dokumentation) — gatewayn är **virtuell och integrerad i BCM
  (J519)** på de flesta PQ25-bilar; BCM:ens diagnostiska adress är J519
- **diagnostics.vis4vag.com** — VW Caddy (2K) / Polo (6R) modul- och diagnosdokumentation
- **ISO 14229-1** — tjänsterna 0x10/0x19/0x22/0x3E och DID-blocket F180–F19F
- **r/CarHacking, PEAK-forum, ODXDATA** — metoden att proba 0x700+ med `3E` för att hitta
  modulernas ID:n

*Tabellen är en karta, inte en garanti. Bilens egen gateway-lista är sanningen om din bil.*
