# Läsa av och identifiera CAN-ID:n — Caddy 2018 (PQ25) och VAG i allmänhet

> Sammanställt 2026-11-29. Praktisk handbok: hårdvara, mjukvara, metodik, dokumenterade
> ID:n och de fällor som kostar mest tid. Allt är **läsning** — inget här skickar något på
> bussen, och det är avsiktligt.

---

## 0. Det viktigaste först: OBD-uttaget visar nästan ingenting

På VAG-bilar sitter **en gateway (J533)** mellan OBD-uttaget och bilens interna CAN-nät. Den
släpper bara igenom **diagnostikmeddelanden** — den broadcast-trafik som styrdonen skickar
mellan sig filtreras bort. Flera oberoende källor säger samma sak: snurrar du en sniffer i
OBD-uttaget på en VW ser du i praktiken bara det som ett diagnosverktyg självt skickar.

**Konsekvenser:**

- Att sniffa i OBD-uttaget duger för att se **vad VCDS/ODIS frågar efter** (nyttigt i sig —
  det ger dig en lista på frågor och svar), men inte för att hitta t.ex. ABS-hastigheten.
- Vill du se den riktiga trafiken måste du **tap:a bussen fysiskt**: vid ett styrdon, vid
  gateway-kontakten, eller på kabelstammen mellan dem.
- Gateway kan också kräva autentisering för vissa tjänster (t.ex. Security Access) — då hjälper
  ingen sniffer, du behöver rätt verktyg.

---

## 1. Hårdvara

| Krav | Varför |
|---|---|
| **Tvåkanalig eller enkel CAN-adapter, 500 kbit/s** | PQ-plattformen kör 500 k på de flesta bussar |
| **Listen-only / silent mode** | Adaptern får aldrig kunna sända, se § 2 |
| **120 Ω terminering** (eller korrekt avslutad tap) | Reflexer ger trasiga ramar och falska felkoder |
| Separat matning eller USB-matning | Adaptern ska inte belasta bussen |

Vanliga adaptrar (prisnivå låg → hög):

| Adapter | Not |
|---|---|
| **CANable 2.0 / CANtact / "gs_usb"-kloner** | Öppen firmware, fungerar med SocketCAN/can-utils. Billigast som fungerar bra. |
| **USBtin** | Enkel, seriell, bra för nybörjare |
| **PEAK PCAN-USB** | Robust, bra drivrutiner, vanlig i yrkessammanhang |
| **Kvaser Leaf** | Proffsklass, dyrast |
| **OBDLink / ELM327** | **Duger inte** för sniffing — de pratar ett fråga/svar-protokoll, de visar inte rå trafik |

---

## 2. Säkerhet på bussen — läs innan du kopplar in

- **Listen-only, alltid.** Ett dokumenterat exempel: en sniffer som råkade sända med ett ID som
  krockade med en styrdonsadress fick ABS-modulen att koppla ner sig från nätet. Bilen blev
  sämre av att man tittade på den.
- **Koppla aldrig in en sändande nod på broms-/ABS-bussen.**
- **Rör inte bussen under körning** om du inte måste; logga på rullande landsväg eller bänk.
- Räkna med **felkoder** i gatewayn efter ingrepp. Läs ur och rensa dem efteråt och notera dem
  — de är ofta bara "kommunikationsfel", men du ska veta om det.
- **Aldrig** klippta kablar på ett fordon du ska köra igen utan att dokumentera allt.

---

## 3. Var du kopplar in dig — VAG:s bussar och färger

Från VAG-dokumentation (PQ-familjen; PQ35-wikin är den mest detaljerade och PQ25 är nära släkt
— **verifiera färgerna på din bil**):

| Buss | CAN Low | CAN High | Hastighet | Typiska moduler |
|---|---|---|---|---|
| **Antrieb / Drivetrain** | orange/brun | orange/blå (eller gul) | 500 kbit/s | Motor (01), Växellåda (02), ABS/ESP (03), Airbag (15) |
| **Komfort** | orange/brun | orange/grön | 100 k (äldre) / 500 k (nyare) | Centralelektrik (09), dörrar, klimat |
| **Diagnos** | orange/brun | orange/röd | 500 kbit/s | Gateway (19) → OBD-uttag |
| **Instrument/Cluster** | orange/brun | orange/blå | 500 kbit/s | Kombiinstrument (17), Gateway (19) |
| **Extended / assistans** | grå/röd | grå/vit | 500 kbit/s | ACC (13), Lane Change (3C), TPMS (65), kamera (A5) |
| **LIN** (inte CAN) | — | — | 19,2 kbit/s | Generator, regnsensor m.m. |

**Praktiska tappunkter, i ordning efter enkelhet:**

1. **Gateway-kontakten (J533)** — här möts bussarna; du ser flera nät på ett ställe.
2. **Baksidan av OBD-uttaget** — samma kablar som pinn 6/14, men *före* gateway-filtret? Nej:
   pinn 6/14 går *till* gateway. Tap:a hellre på diagnosbussens kablar direkt.
3. **Instrumentklustret (17)** — lätt att komma åt, och det är här hastighet/varvtal finns
   som *presentation*, vilket gör korrelationen enkel.
4. **ABS/ESP-kontakten (03)** — här finns hjulhastigheterna; bäst för hastighet, men sämst
   ställe att göra fel på.

OBD-uttagets pinnar (standard): **6 = CAN High**, **14 = CAN Low**, 4/5 = jord, 16 = +12 V.
Pinn 3/11 används för andra bussar på en del bilar.

---

## 4. Mjukvara

| Verktyg | Roll |
|---|---|
| **can-utils** (`candump`, `cansniffer`, `canplayer`) | Grundläggande inspelning och översikt |
| **python-can** | Skriptning, filtrering, korrelation, CSV |
| **SavvyCAN** | GUI för reverse engineering: ID-översikt, bitflip-vy, grafer, DBC-redigering |
| **Wireshark + CAN Live IDs** | Se vilka ID:n som faktiskt rör sig över tid |
| **cantools** | Dekoda/logga med DBC, generera C/Python |
| **cabana** (comma.ai) | Öppna loggar, koppla signaler mot videografi |

Grundkommandon (SocketCAN på Linux; på macOS använd `python-can` med `gs_usb`-backend):

```bash
# sätt upp gränssnittet i listen-only, 500 kbit/s
sudo ip link set can0 up type can bitrate 500000 listen-only on

# all trafik, med tidsstämpel, till fil
candump -td -l can0

# bara visa vilka ID:n som rör sig (snabbast överblick)
cansniffer can0

# filtrera fram ett spann
candump can0,1A0:7FF
```

---

## 5. Metodik — så identifierar du ett ID på riktigt

Det här är arbetssättet som faktiskt leder framåt, i ordning:

**Steg 1 — Baseline.** Tändning på, motor av, allt avstängt. Logga 60 s. Spara.

**Steg 2 — En variabel i taget.** Gör *en* sak, logga 30–60 s, spara med beskrivande namn:

| Test | Vad du gör | Vad du letar efter |
|---|---|---|
| Varvtal | Tomgång → 2 000 rpm → 3 000 rpm | Ett 16-bitarsfält som följer jämnt |
| Hastighet | Rullande i jämn fart (bänk eller säker väg) | 16-bitars räknare, ofta med "impulser/km" |
| Broms | Trampa på bromsen | En bit som går 0→1 |
| Ratt | Vrid ratten | Ett vinkelfält, teckenbytande |
| Växel | Växla upp genom registret | Ett litet fält (3–4 bitar) som stegar |
| Temperatur | Varmkörning | Ett fält som stiger långsamt, offset −40 °C |

**Steg 3 — Filtrera.** Ett ID som inte ändrar *någon* byte under ett test är inte ditt ID.
Ett ID som ändras i takt med signalen är kandidat.

**Steg 4 — Hitta byten.** Jämför ramar före/efter: vilken byte ändras? Ofta är det en
16-bitars storhet över två byten.

**Steg 5 — Bestäm skalning.** Jämför med ett *oberoende* mått: OBD PID 0x0D (hastighet) eller
0x0C (varvtal) samtidigt som du loggar. Passar `värde × k + m`? Det är den enklaste vägen till
en giltig formel — och den metod som används i publicerad CAN-forskning (korrelation > 0,9
mellan CAN-fält och OBD-PID:er räknas som träff).

**Steg 6 — Hitta checksumma och räknare.** Nästan alla VAG-ramar har:
- en **rullande räknare** (nibble som ökar 0→F→0),
- en **checksumma** (XOR eller summa över några byte, ofta sista byten).

Hitta dem genom att titta på ramar där *bara* räknaren ändrats: då syns checksummans beroende.

**Steg 7 — Skriv DBC och verifiera.** Dekoda live med `cantools` och jämför mot klustret. Först
när två oberoende källor stämmer är ID:t identifierat.

---

## 6. ID:n som är dokumenterade för VAG/PQ

Dessa är belagda i öppen källkod/dokumentation för **PQ-plattformen** och är de bästa
startpunkterna. **Verifiera på din bil** — PQ25 kan avvika från PQ35.

### Broms/ABS (hjulhastighet, den vanligaste "var hittar jag hastigheten"-frågan)

| ID | Namn | Period | Innehåll |
|---|---|---|---|
| **0x1A0** | Bremse_1 | 10 ms | Hjulhastighet, 16-bitars råvärde i bitar 17–31. **Huvudkälla för hastighetsmätaren.** |
| **0x4A0** | Bremse_3 | 10 ms | Hjulhastighet redundant (samma som Bremse_1). En del kluster kräver den. |
| **0x5A0** | Bremse_2 | 20 ms | Varvtal mitt, 16-bit + tidsräknare + **odometerimpulser (6 bitar)** |
| **0x3A0** | Bremse_10 | 20 ms | Individuella hjulimpulser, 10 bitar vardera (VL, VR, HL, HR) |

Dokumenterat samband: **~21,98 impulser per kilometer** — användbart för att verifiera att du
hittat rätt fält (räkna impulser över en känd sträcka).

### Exempel på korrelationsfynd (VAG, från publicerad metodik)

| Signal | ID | Byte |
|---|---|---|
| Varvtal | 0x280 | 3 |
| Insugstryck | 0x588 | 4 |
| Luftmassa (MAF) | 0x288 | 6 |

Behandla dessa som **exempel på att metoden fungerar**, inte som sanning för din bil.

### Övrigt

- **0x7DF** — funktionell OBD-broadcast
- **0x7E0–0x7E7** — fysiska förfrågningar till ECU 1–8
- **0x7E8–0x7EF** — respektive ECU:s svar
- **0x7xx-serien** är standardiserad; allt annat är tillverkarspecifikt.

---

## 7. Diagnostiken — UDS/ISO-TP, den del du kan läsa direkt

Det här är trafiken som **faktiskt syns** i OBD-uttaget, och den är standardiserad:

```
Förfrågan  → 0x7DF (funktionell) eller 0x7E0+n (fysisk)
Svar       ← 0x7E8+n
```

Ramformat (ISO-TP):

| Typ | Första nibble | Betydelse |
|---|---|---|
| **SF** Single Frame | 0x0X | X = antal databitar, resten är payload |
| **FF** First Frame | 0x1X | X = total längd (12 bitar) |
| **CF** Consecutive | 0x2X | fortsättning, X = sekvensnummer |
| **FC** Flow Control | 0x3X | mottagaren säger "skicka" |

Tjänster du känner igen direkt:

| SID | Tjänst | Svar |
|---|---|---|
| 0x10 | Diagnostic Session Control | 0x50 |
| 0x22 | Read Data By Identifier | 0x62 |
| 0x19 | Read DTC Information | 0x59 |
| 0x2E | Write Data By Identifier | 0x6E |
| 0x27 | Security Access | 0x67 (eller 0x7F nekad) |
| 0x31 | Routine Control | 0x71 |

**Svar = förfrågan + 0x40.** Negativt svar är alltid **0x7F** följt av SID och en NRC
(t.ex. `0x7F 0x22 0x31` = "request out of range").

**Knepet för att lära sig bilens egna ID:n:** logga medan **VCDS** jobbar. Då ser du exakt
vilka frågor VCDS skickar till gatewayn för att hämta en sensor — och kan återskapa dem själv
med `python-can` + `isotp`. Det är den mest effektiva vägen in i en gateway-skyddad VAG-bil.

---

## 8. Bit- och byte-arbete — där de flesta gissar fel

| Fallgrop | Regel |
|---|---|
| **Byte order** | DBC är oftast **Motorola (big-endian)**; många handskrivna verktyg antar Intel. Provmät båda. |
| **Startbit** | Räknas olika i DBC (MSB) och i rådata (LSB). Rita upp ramen på papper. |
| **Tecken** | Ratten och moment är signed; allt annat oftast unsigned. |
| **Nibbles** | Räknare och växel ligger ofta i en halv byte. |
| **Offset** | Temperatur är nästan alltid `raw − 40`. |
| **Skalning** | `faktor/divisor` — hitta genom att jämföra två kända punkter. |
| **Trunkering** | En del fält är 10 eller 12 bitar, inte 8/16. |

Kontrollsummor: testa XOR över byte 0..n−2, sedan summa mod 256, sedan VAG:s egna
tabellvarianter. Rullande räknare: nibble som går 0..F.

---

## 9. DBC — filen som gör ID:t användbart

```dbc
VERSION ""

NS_ :

BS_:

BU_: ABS CLUSTER

BO_ 416 Bremse_1: 8 ABS
 SG_ WheelSpeedRaw : 17|16@0+ (1,0) [0|65535] "" CLUSTER
 SG_ Counter : 39|4@0+ (1,0) [0|15] "" CLUSTER

BO_ 1440 Bremse_2: 8 ABS
 SG_ OdometerImpulses : 24|6@0+ (1,0) [0|63] "" CLUSTER
```

`416` = 0x1A0, `1440` = 0x5A0. Läs med cantools:

```python
import cantools
db = cantools.database.load_file("caddy.dbc")
msg = db.get_message_by_frame_id(0x1A0)
print(msg.decode(bytes.fromhex("0011223344556677")))
```

En DBC som är verifierad mot två oberoende källor är värd mer än tio timmar gissning.

---

## 10. Färdigt skript: logga, filtrera, korrelera

```python
import can, csv, time

bus = can.Bus(interface="socketcan", channel="can0", receive_own_messages=False)
rows, t0 = [], time.time()
with open("caddy-log.csv", "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["t", "id", "data"])
    while time.time() - t0 < 60:          # 60 s per test
        msg = bus.recv(timeout=1.0)
        if msg is None or msg.is_error_frame:
            continue
        w.writerow([f"{time.time() - t0:.3f}", hex(msg.arbitration_id),
                    msg.data.hex()])
        rows.append(msg)

bus.shutdown()

# vilka ID:n ändrade sig under testet? (grovt men effektivt)
from collections import defaultdict
seen = defaultdict(set)
for m in rows:
    seen[m.arbitration_id].add(m.data)
for can_id, variants in sorted(seen.items()):
    print(f"{can_id:#05x}  {len(variants):3d} varianter")
```

ID:n med många varianter är de som bär data. Kombinera med `candump -td -l` för rå logg och
SavvyCAN för att se bitarna grafiskt.

---

## 11. Fällor som kostar mest tid

| Fälla | Symptom | Lösning |
|---|---|---|
| **Gateway** | Nästan ingen trafik i OBD-uttaget | Tapa bussen vid ett styrdon |
| **Fel bithastighet** | Inga ramar alls, eller bara felramar | PQ kör oftast 500 k; komfortbuss kan vara 100 k |
| **Ingen terminering** | Sporadiska felramar | 120 Ω i vardera änden |
| **Sändande adapter** | Styrdon kopplar ner, nya felkoder | `listen-only on` |
| **Single-wire-fallback** | En buss "försvinner" vid kabelbrott | Bussen går över till 100 k single wire — leta kabelbrott |
| **Bussen sover** | Tyst efter ~30 s | Väck med dörr/tändning, eller logga under aktivitet |
| **Klonar ett ID** | Du skriver över ett styrdons data | Gör det aldrig; läs bara |

---

## 12. Checklista för din Caddy 2018

1. **Bekräfta bussarna:** mät vilka kablar som är CAN H/L vid gateway-kontakten och vilka
   hastigheter de kör (500 k respektive ev. 100 k).
2. **Logga diagnosbussen** i OBD-uttaget medan VCDS läser en sensor → du får bilens egna
   UDS-förfrågningar.
3. **Tap:a drivlinebussen** (motor/ABS) och leta **0x1A0** — finns den, är det hastigheten.
4. **Verifiera mot klustret:** jämför `raw × k` mot visad hastighet vid två punkter.
5. **Hitta räknare/checksumma** på 0x1A0 innan du någonsin *överväger* att sända (och då bara
   på bänk).
6. **Skriv DBC** med de ID:n du verifierat, versionshantera den i git.
7. **Spara loggarna** med beskrivande namn per test — de är ditt datamaterial.

---

## 13. Källor

- **pq35.de-wikin, "General Info / Can Bus"** — bussar, kabelfärger, baudrate, LIN 19,2 k
- **pandolfipedro/pq35-abs-emulator** (GitHub, öppen källkod) — 0x1A0/0x4A0/0x5A0/0x3A0,
  fältlayouter, 21,98 impulser/km
- **CSS Electronics** — CAN sniffing-metodik, listen-only, Wireshark CAN Live IDs, AI-workflow
- **Craig Smith, *The Car Hacker's Handbook*** (No Starch) — reverse engineering-kapitlet
- **ISO 15765-4 / ISO 14229** — OBD-CAN-ID:n (0x7DF/0x7E0/0x7E8), ISO-TP-ramar, UDS-tjänster
- **SpringfieldVW / VAG-nätverksdokumentation** — drivline-, komfort-, infotainment- och
  diagnosbussarnas hastigheter
- **HackMag / Dauntless Devices / r/CarHacking** — VAG-gatewayn filtrerar OBD-uttaget
- **Voltlog #342** — VW PQ35-kluster hackat med SavvyCAN + CANtact (samma arbetsflöde)

*Allt ovan är läsning. Skickar du egna ramar på en buss med ABS och motorstyrning är det du
som äger konsekvenserna — och på en bil du kör på bana är det dessutom dina egna bromsar.*
