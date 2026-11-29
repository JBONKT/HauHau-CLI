# Identifiera "security codes" — UDS seed/key, SKC, SFD och vad AI/script faktiskt kan göra

> Sammanställt 2026-11-29. Avser diagnostiksäkerhet på VAG-bilar (Caddy 2018 / PQ25) och på
> styrdon på bänk.
>
> **Vad det här dokumentet är:** en genomgång av *vilka* spärrar som finns, hur de syns på
> CAN-bussen, hur man loggar och analyserar dem systematiskt, och var AI/script faktiskt
> hjälper.
>
> **Vad det inte är:** ingen nyckelgenerator. De bilmodells- eller styrdonsspecifika
> algoritmerna (VAG:s seed→key-funktioner, SKC-beräkning, immo-off) står inte här, och det är
> ett medvetet val — se § 1.

---

## 0. Fem olika saker som alla kallas "security code"

| Namn | Vad det är | Var det hanteras |
|---|---|---|
| **UDS SecurityAccess (0x27)** | Seed/key-handskakning: ECU skickar ett seed, testaren räknar ut en key | Diagnosprotokollet, ISO 14229 |
| **SKC / PIN** | Immobilizerns hemliga kod (5-siffrig historiskt, 7-siffrig med datum + WSC) | Immobilizer-styrdonet, ges av ÅF |
| **Component Protection** | Komponentskydd: ECU/kluster måste "giftas" med bilen | Online mot VW:s system |
| **SFD / SFD2** | Schutz Fahrzeug Diagnose: token per skrivoperation (MQB Evo/MEB, från ~2020/2024) | Online, GeKo |
| **GeKo-konto** | Säljarens/verkstadens inloggning (PIN + SecurID-token) | VW:s portal |

Alla fem är **autentisering**, men bara den första är något du kan studera fritt på ett eget
styrdon på bänk. De andra fyra kräver i praktiken behörighet — det är själva poängen med dem.

---

## 1. Gränsen — och varför den finns

Det här dokumentet hjälper dig att **förstå, logga och analysera** autentisering. Det ger dig
inte färdiga nycklar, och det är inte försiktighet på pin-känsla:

- Att ta fram SKC eller immobilizerkoder för **en bil du inte äger** är i praktiken
  förberedelse för stöld och försäkringsbedrägeri. Det är den del av området som leder till
  åtal, inte till att bilen startar.
- Att ta fram dem för **din egen bil** är ofta onödigt: antingen har du koden (ÅF, servicebok,
  tidigare dokumentation), eller så gör auktoriserad part jobbet på 20 minuter med ODIS/GeKo.
- Den legitima yrkesanvändningen (lås- och nyckelsmedja, verkstad) sker med **licensierade
  verktyg och dokumentation** — Abrites/AVDI, ODIS, eller tillverkarens portal. Det är den
  vägen som håller juridiskt, och den är billigare än att bygga egna verktyg.

Därför: protokoll, metodik, loggning, analys, AI-användning — ja. Modellspecifika algoritmer
och immo-off — nej.

---

## 2. Protokollet: UDS 0x27, steg för steg

Standardiserat i **ISO 14229**. Allt nedan är allmänt dokumenterat.

```
Testare → ECU:   27 01            # requestSeed, nivå 1
ECU → Testare:   67 01 AA BB CC DD  # seed (här 4 byte)
Testare → ECU:   27 02 11 22 33 44  # sendKey, nivå 1 (udda nivå + 1 = key-nivå)
ECU → Testare:   67 02            # positivt svar = upplåst
```

**Regler som avgör allt:**

| Regel | Värde (typiskt) | Vad det betyder |
|---|---|---|
| Seed-fönster | ~5 s | Seed blir ogiltigt om du dröjer |
| **S3-timeout** | ~5 s | Tystnad → sessionen faller tillbaka till default och **alla nivåer låses igen** |
| **Delay timer** | ~10 s | Efter fel nyckel blockeras nya seed-anrop |
| **Försöksgräns** | 3 | Fler fel → låsning |
| Seed-längd | 2–16 byte | Avslöjar om det är en enkel funktion eller krypto (CMAC/AES) |

Negativa svar (`7F 27 <NRC>`):

| NRC | Betydelse | Vad du gör |
|---|---|---|
| **0x35** | invalidKey — nyckeln stämmer inte | Räkna om; ofta fel byte order |
| **0x36** | exceededNumberOfAttempts | Sluta. Vänta. Läs på. |
| **0x37** | requiredTimeDelayNotExpired | Vänta ut delay-timern |
| 0x24 | requestSequenceError | Skickade key före seed |
| 0x22 | conditionsNotCorrect | Fel session (kräver t.ex. extended session 0x03 först) |
| 0x31 | requestOutOfRange | Nivån finns inte på den här ECU:n |
| 0x12 | subFunctionNotSupported | Samma som ovan, annan NRC |

**Praktisk insikt:** är seedet 16 byte och ser slumpmässigt ut är det med stor sannolikhet
CMAC/AES bakom — då är gissning meningslös och enda vägen är den licensierade. Är seedet 2–4
byte och återkommande finns det struktur att hitta.

---

## 3. Så här ser det ut i en riktig logg

```
candump -td can0,7E0:7EF
 (000.123) can0 7E0#0227010000000000
 (000.135) can0 7E8#066701AABBCCDD0000
 (000.456) can0 7E0#062702112233440000
 (000.470) can0 7E8#0267020000000000
```

Läs så här: `02` = ISO-TP single frame med 2 databitar, `27 01` = requestSeed nivå 1,
`06 67 01 AA BB CC DD` = svar med 4-byte seed.

Det du letar efter i en stor logg:

- **Vilka nivåer** förekommer (0x01, 0x03, 0x05 … — udda = seed, jämn = key).
- **Vilken ECU** (vilken 0x7E0+n).
- **Seed-längd och variation** — samma seed varje gång? Då är RNG:n svag och dålig, vilket är
  ett *fynd* i sig.
- **Tid mellan seed och key** — avslöjar om verktyget räknar eller slår upp i tabell.

---

## 4. Skript 1: logga och strukturera seed/key-par (eget styrdon på bänk)

```python
"""Fångar 0x27-sekvenser från ett eget ECU på bänk och sparar dem som par.

Kör mot ett styrdon DU äger, på bänk, med en ECU som redan är upplåst för ändamålet.
"""
import can, isotp, json, time

def capture(channel="can0", tx=0x7E0, rx=0x7E8, level=0x01, count=20, gap=0.05):
    bus = can.Bus(interface="socketcan", channel=channel)
    tp = isotp.socket(timeout=2)
    tp.bind(bus, rxid=rx, txid=tx)
    pairs = []
    for _ in range(count):
        tp.send(bytes([0x27, level]))                    # requestSeed
        answer = tp.recv()
        if not answer or answer[0] != 0x67:
            print("inget seed:", answer.hex() if answer else "timeout")
            break
        seed = answer[2:]
        pairs.append({"seed": seed.hex(), "t": time.time()})
        print("seed:", seed.hex())
        time.sleep(gap)                                   # håll seed-fönstret
    tp.close()
    bus.shutdown()
    return pairs

if __name__ == "__main__":
    data = capture()
    with open("seedpairs.json", "w") as fh:
        json.dump(data, fh, indent=1)
    print(f"{len(data)} seed insamlade")
```

Poängen med det här skriptet är **insamlingen**, inte nyckeln: med 20–200 seed kan du avgöra
om utdata är slumpmässig (entropi ≈ 8 bit/byte) eller strukturerad.

---

## 5. Skript 2: hitta alla 0x27-sekvenser i en befintlig candump-logg

```python
"""Plockar ut seed/key-utbyten ur en candump-logg (-l eller -td)."""
import re, sys, collections

LINE = re.compile(r"\(?([\d.]+)\)?\s+(\w+)\s+([0-9A-Fa-f]+)#([0-9A-Fa-f]+)")

def frames(path):
    for raw in open(path, errors="replace"):
        m = LINE.search(raw)
        if m:
            t, ch, cid, data = m.groups()
            yield float(t), int(cid, 16), bytes.fromhex(data)

def uds_payload(data: bytes) -> bytes | None:
    """Plocka ut UDS-payload ur en ISO-TP single frame."""
    if not data or data[0] >> 4 != 0:      # bara SF hanteras här
        return None
    length = data[0] & 0x0F
    return data[1:1 + length]

def main(path):
    levels = collections.Counter()
    statuses = collections.Counter()
    for t, cid, data in frames(path):
        p = uds_payload(data)
        if not p or len(p) < 2:
            continue
        sid, sub = p[0], p[1]
        if sid == 0x27:
            levels[sub] += 1
        elif sid == 0x7F and p[1] == 0x27:
            statuses[p[2]] += 1
    print("0x27-nivåer:", {hex(k): v for k, v in sorted(levels.items())})
    print("NRC:", {hex(k): v for k, v in sorted(statuses.items())})

if __name__ == "__main__":
    main(sys.argv[1])
```

Det här är den mest värdefulla analysen du kan göra utan att röra algoritmen: **vilka nivåer
finns, hur ofta, och vilka fel**. NRC 0x35 i mängd = verktyget räknar fel (oftast byte order).
NRC 0x22 = du är i fel session.

---

## 6. Snabbanalys av insamlade seed

| Test | Vad det avslöjar |
|---|---|
| **Entropi per byte** (~8 bit = slump, låg = struktur) | Om det är krypto eller en enkel funktion |
| **Unika seeds / totalt** | Låg andel unika = svag RNG (ett fynd) |
| **Samma seed efter omstart?** | Statisk seed = återupprepningsbar inloggning |
| **XOR mellan på varandra följande seed** | Avslöjar LFSR/räknarstruktur |
| **Seed-längd** | 2–4 byte → struktur finns; 16 byte → CMAC/AES |
| **Byte 0 konstant?** | Då är seedet delvis räknare |

```python
from collections import Counter
from math import log2

def entropy(values):
    n = len(values)
    return -sum((c / n) * log2(c / n) for c in Counter(values).values())

pairs = [bytes.fromhex(p["seed"]) for p in __import__("json").load(open("seedpairs.json"))]
for i in range(len(pairs[0])):
    col = [p[i] for p in pairs]
    print(f"byte {i}: entropi {entropy(col):.2f} bit, unika {len(set(col))}/{len(col)}")
```

---

## 7. Var AI faktiskt hjälper — och var den inte gör det

Ärlig sammanfattning, baserad på hur seed/key faktiskt knäcks i praktiken (statisk analys av
firmware, portning av hjälprutiner, SMT, meet-in-the-middle, eller helt enkelt svag RNG i
ECU:n):

| Uppgift | AI/LLM | Kommentar |
|---|---|---|
| Parsa och klassificera stora CAN-loggar | **Ja, mycket bra** | "Hitta alla 0x27-sekvenser, gruppera per ECU, lista NRC" |
| Generera skript och DBC:er | **Ja** | Det du ser i § 4–6 |
| Sammanfatta firmware-symboler, hitta konstanta tabeller | **Ja, som assistent** | Subsekvensmatchning mot kända rutiner |
| Bygga testvektorer och enhets-tester för en funnen rutin | **Ja** | När du redan har kandidatfunktionen |
| **Räkna ut nyckeln ur seed** | **Nej** | Determinism, inga träningsdata, kryptografiskt motstånd |
| Hitta CMAC/AES-nycklar | **Nej** | Kräver läckage eller sidokanal, inte statistik |
| Gissa sig fram mot en ECU i bil | **Nej — och skadligt** | 3 försök, sedan låst; du bränner tid och tålamod |

Notera vad forskningen själv säger: verktyg som försöker härleda *diagnostiska formler*
automatiskt (t.ex. genetisk programmering på sensorvärden) **utesluter uttryckligen seed-key-
kryptering** som för svårt. Det är en bra illustration: AI-metoderna fungerar på mätvärden och
protokollstruktur, inte på autentisering.

**Så använd AI rätt:** låt den skriva loggparsern, föreslå entropitester, sammanfatta
firmwarefynd och hålla ordning i beviskedjan. Låt den inte "lösa" kryptot.

---

## 8. Den legitima vägen till koden för en riktig bil

| Situation | Väg |
|---|---|
| Din egen bil, du har koden | Servicebok, ÅF, tidigare faktura — leta där först |
| Nyckel ska läras in | **ODIS Service + GeKo** hos ÅF eller auktoriserad verkstad (kräver personlig inloggning + SecurID) |
| Kluster/ECU bytt | Samma: online-anslutning, komponent­skydd släpps online |
| Immobilizer III (äldre bil) | Koden kan ibland läsas ur kluster/ECU med ägarhandlingar som grund; ÅF kan fortfarande ta fram den |
| Du är låssmed/verkstad | Licensierade verktyg (Abrites/AVDI) med tillverkarens godkännande — det är den spårbara vägen |

VW **slutade ge ut SKC till ägare** — därför går de flesta i dag via online-anslutning i
stället för en kod. Det är också skälet att "leta rätt på koden" oftast är fel ingång: rätt
fråga är *vilken behörighet behöver jag*.

---

## 9. Verktyg för analys (bänk, eget styrdon)

| Verktyg | Roll |
|---|---|
| **python-can + isotp** | Läsning, seed/key-sekvenser, egna tester |
| **candump / can-utils** | Rå logg |
| **SavvyCAN** | Översikt, filter, export |
| **Wireshark** | Se sekvenser över tid |
| **Ghidra / Binary Ninja** | Statisk analys av firmware (kandidatfunktioner, tabeller) |
| **Z3 / SMT** | Låsa upp små obfuskeringar när strukturen är känd |
| **ent / egna entropitester** | Avgöra om utdata är slump |

---

## 10. Fallgropar som kostar mest

| Fälla | Konsekvens |
|---|---|
| **Tre fel försök** | Låsning + delay; på en del ECU även efter tändningscykel |
| **S3-timeout 5 s** | Sessionen faller tillbaka, nivån låses om — mitt i en sekvens |
| **Seed-fönstret 5 s** | Gamla seedet blir ogiltigt; räkna färdigt *innan* du begär seed |
| **Fel byte order i nyckeln** | NRC 0x35 som ser ut som "fel algoritm" men bara är endianness |
| **Fel session** | 0x27 kräver ofta extended session (0x10 0x03) först → NRC 0x22 |
| **Gateway** | OBD-uttaget ser bara diagnostik; du måste tapa bussen (se can-id-lasning.md) |
| **Strömavbrott under skrivning** | Det är så styrdon dör — laddare på, alltid |

---

## 11. Checklista

1. Bestäm **vilken** av de fem spärrarna du faktiskt har framför dig (§ 0).
2. Är det din bil? Börja med servicebok/ÅF — koden finns ofta redan.
3. Ska du forska: **skaffa ett eget styrdon på bänk**. Gör det aldrig mot en bil i trafik.
4. Logga först, rör inget. Klassificera nivåer och NRC (§ 5).
5. Mät entropi och unika seeds innan du drar slutsatser (§ 6).
6. Är seedet 16 byte slumpmässigt: acceptera att det är krypto och ta den licensierade vägen.
7. Dokumentera varje försök med tidsstämpel — både för din egen skull och för att kunna visa
   vad du gjort.

---

## 12. Källor

- **ISO 14229-1** (UDS) — service 0x27, subfunktioner, NRC-listan
- **ISO 15765-2** (ISO-TP) — SF/FF/CF/FC
- **AUTOSAR DCM** — `DcmDspSecurityRow`, konfiguration av försöksgräns och delay
- Simma Software: "UDS Security Access (0x27) vs Authentication (0x29)" — NRC-tabell
- 0x27 SecurityAccess-guide (seed/key, delay-timer 10 s, låsning efter 3 försök)
- **Ross-Tech VCDS-dokumentation** — 7-siffrig PIN/SKC med datum + WSC, Immobilizer III
- VW/Skoda ÅF-dokumentation och ODIS-guider om **GeKo** (PIN + SecurID, komponentskydd,
  online-kodning)
- ReverseEngineer.net: "Seed-to-Key Reverse Engineering for Automotive ECUs" — obfuskerade
  tabeller, portning av hjälprutiner, SMT, meet-in-the-middle
- NMFTA / Ben Gardiner: "How Crypto Gets Broken by YOU" — varför seed/key brister (svag RNG,
  replay, RE av diagnosprogram)
- "Towards Automatically Reverse Engineering Vehicle Diagnostic Protocols" — automatisk
  härledning av diagnostiska formler, med **uttryckligt undantag för seed-key-kryptering**

*Dokumentet beskriver protokoll och metod. Nycklarna till en bil du inte äger är inte en
teknisk fråga — det är någon annans egendom.*
