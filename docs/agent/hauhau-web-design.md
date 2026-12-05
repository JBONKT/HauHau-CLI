# Designförslag: Hauhau Web

> **Antagande.** Webben är samma agent som i README — minne, journal, skills,
> eval/tune/evolve — men i webbläsaren i stället för terminalen. Ett fjärde
> front-end vid sidan av `--plain`, fullskärm och `--tui`.
>
> Om du i stället vill ha en fristående app: säg till, så görs grunden om.
> Designsystemet nedan håller ändå.

| | |
| --- | --- |
| **Status** | Design (inte implementerat) |
| **Yta** | Svenska · kod/API/config engelska |
| **Bindning** | `127.0.0.1` only · ingen CDN · ingen telemetri |
| **Relaterat** | `README.md`, `hauhau-blueprint.md`, `hauhau-saknar-50.md` |

---

## Innehåll

1. [Mål och icke-mål](#1-mål-och-icke-mål)
2. [Designprinciper](#2-designprinciper)
3. [Skärmkarta](#3-skärmkarta)
4. [Sessionsvyn](#4-sessionsvyn--huvudlayout)
5. [Insiktspanelen](#5-insiktspanelen)
6. [Designsystem](#6-designsystem)
7. [Bekräftelsedialog](#7-bekräftelsedialogen-shell_confirm)
8. [Teknisk ram](#8-teknisk-ram)
9. [Tillgänglighet](#9-tillgänglighet)
10. [Brytpunkter](#10-brytpunkter)

---

## 1. Mål och icke-mål

### Mål

| # | Mål | Motivering |
| ---: | --- | --- |
| 1 | **Göra det osynliga synligt** | Promptbudget per slot, cache-reuse, minnes-decay, eval, audit — det CLI:t gömmer bakom `/context`, `/perf`, `/eval`, `/audit stats`. |
| 2 | **Kännas snabb trots ~26 tok/s** | Aldrig slösa skärmtid: samma disciplin som `_panel_signature` och 200 ms-markdown. |
| 3 | **Resultat ≠ prosa** | Verktygsutdata är auktoritativt; modellens text är det inte. Skillnaden ska synas i *layout*, inte bara i ord. |

### Icke-mål (v1)

| Nej | Varför |
| --- | --- |
| Molnsync, konton, CDN | Allt self-hostat; nätverksfliken ska vara tom. |
| Webbaserad terminalemulator | HauTerm behöver riktig pty — vim/top hör hemma i terminalen. |
| Mobil först | Arbetsyta på laptop, inte telefon. |

---

## 2. Designprinciper

```mermaid
flowchart LR
  R[Resultat vinner] --> L[Layout skiljer tool / prosa]
  F[Ingen frame utan ändring] --> V[Virtualiserat transcript]
  K[Tangentbord först] --> P[CLI-paritet]
  O[Lokalt är ett löfte] --> N[Tom nätverksflik]
  S[Svenska yta] --> E[Engelska API]
  A[Aldrig tyst fel] --> B[Bricka + åtgärd]
```

| Princip | Konkret regel |
| --- | --- |
| **Resultatet vinner över prosan** | Verktygskort har statusord (`ok`, `failed`, `blocked`, `declined`, `unconfirmed`, `timeout`, `capped`) i **fast kolumn**. Modellens brödtext får aldrig ett ✓ från UI:t. |
| **Ingen frame utan ändring** | Statuspanelen diffar sin signatur. Markdown re-parsas max var **200 ms**. Transcriptet virtualiseras. |
| **Tangentbord först** | Ctrl-C avbryter · F2 / `/` → prompt · Ctrl-K palett · Ctrl-Y kopiera · PgUp fryser vyn. |
| **Lokalt är ett löfte** | Inga webbfonter, ingen telemetri, ingen ikon-CDN. |
| **Svenska i ytan** | Palett & mikrocopy: `ai <fråga>`, `:kör`, `:rensa`. Config/API behåller engelska. |
| **Aldrig tyst fel** | Saknad FDA, saknad GGUF, avvisad cache-reuse → synlig bricka med åtgärd, aldrig en tom lista. |

---

## 3. Skärmkarta

```mermaid
flowchart TB
  ROOT[Hauhau Web]
  ROOT --> S[Session · standard]
  ROOT --> I[Insikt]
  ROOT --> M[Modeller]
  ROOT --> U[Snapshot & Ångra]
  ROOT --> H[Hälsa · onboarding]

  S --> S1[Verktygskort]
  S --> S2[Bekräftelsedialog]
  S --> S3[Avbrott / resume]

  I --> I1["/context · budget"]
  I --> I2["/mem · brain"]
  I --> I3["/journal · brief · sync"]
  I --> I4["/skills"]
  I --> I5["/eval"]
  I --> I6["/tune · /evolve · /prompt"]
  I --> I7["/audit"]
```

| Skärm | CLI-paritet | Roll |
| --- | --- | --- |
| **Session** | ordinary turn | Samtal + verktygskort + bekräftelse |
| **Insikt** | slash-kommandon | Det CLI:t bara tabulerar |
| **Modeller** | `/model` | GGUF, `n_ctx`, `extra_args` per modell |
| **Snapshot & Ångra** | `/undo --list` | Filhistorik under `~/.hauhau/.snapshots` |
| **Hälsa** | first-run | llama-server, GGUF, Metal, rättigheter |

---

## 4. Sessionsvyn — huvudlayout

### Wireframe (≥ 1280 px)

```
┌─ chrome ───────────────────────────────────────┬─ status 320 px ─────┐
│ ⬢ Hauhau   session a3f9 · 02:05:51      ⌘K    │  Gemma-4-E2B     ▾  │
├────────────────────────────────────────────────┤  kontext     8 192  │
│                                                │  trådar          4  │
│  du › hur mycket disk är det kvar egentligen?  │  metall       full  │
│                                                │  state       ready  │
│  ┌ tool ────────────────────────────────────┐  │                     │
│  │ ⚙ shell · df -h / …                      │  │  senaste     3,3 s  │
│  │ OK · 0,4 s · 12 rader     [visa] [⧉]     │  │  fart     38 tok/s  │
│  │ /dev/disk3s3s1  … 109Gi 11% /            │  │  ▁▂▃▅▄▆▅▃▂▁▂▃▅▆     │
│  └──────────────────────────────────────────┘  │                     │
│                                                │  minne          41  │
│  Disken är 11 % full — 109 GB ledigt.          │  journal        47  │
│  Störst hemma: `modeller`, 3,4 GB.             │  skills          2  │
│                                                │  audit    1 204 r   │
│  ⏸ avbruten (Ctrl-C) — servern lever           │                     │
│                                                │  [Mem] [Journal]    │
├─ composer ─────────────────────────────────────┤  [Eval] [Audit]     │
│ › skriv ett meddelande…   ghost: är det kvar…  │                     │
│  ⏎ skicka   ⇥ acceptera   / kommandon          │                     │
└────────────────────────────────────────────────┴─────────────────────┘
```

### Tre blocktyper — aldrig fler

| Block | Visuellt | Innehåll |
| --- | --- | --- |
| **Tur** | Prosa på `surface` | `du ›` + modellens svar, max ~72 tecken bredd |
| **Verktygskort** | Indraget på `surface-2` | Hopfällt: `⚙ name · args · STATUS · tid` · expanderbart stdout · kopiera |
| **Systemnotis** | `text-dim`, en rad | Komprimering, distill, avbrott, *answer hit the cap* |

> **Säkerhetsregeln i UI-form.** Prosa och verktygsutdata har olika yta.
> Det är den enda obligatoriska visuella skillnaden — hela grinden bygger på
> att användaren *ser* skillnaden.

### Statusfältet

Alltid synligt. Animeras aldrig (bara siffror byts).

| `state` | Betydelse |
| --- | --- |
| `ready` | Idle, tar emot input |
| `tänker` | Modell genererar |
| `kör verktyg` | Tool loop aktiv |
| `väntar på dig` | Confirm, eller stuck loop — **inte** “arbetar” |

### Ghost-text

Samma två lager som `suggest.py`:

1. **Deterministisk tabell** — omedelbar, gratis.
2. **Modellförslag** — efter ≥ 10 tecken, 0,9 s debounce.

Renderas som **egen** `span` efter caret (`aria-hidden="true"`), aldrig som
förifyllt fältvärde (annars blir “skriv över mig” standardbeteendet).

---

## 5. Insiktspanelen

Fyra skärmar som faktiskt *behöver* webben — CLI:t räcker inte visuellt.

### 5.1 Kontextbudget (`/context`)

Webbens starkaste skäl att finnas: proportioner + **åtgärd per stapel**.

```
Prompten  5 612 / 8 192 tok   68 %                 [ komprimera nu ]
████████████████████████████████████████░░░░░░░░░░░░

 slot              tok     andel
 ────────────────────────────────────────────────
 verktygsscheman   1 610   ██████████████  29 %
 historik          2 327   ████████████████████  41 %
 minne               620   █████  11 %
 sammanfattning      410   ███  7 %
 regler              340   ███  6 %
 persona             210   ██  4 %
 skills               95   █  2 %

 Verktygsscheman = störst fast kostnad.
 Slå av journal + ui i [tools] groups → −510 tok.   [ gör det ]
```

**Regel:** varje stapel som går att minska har en knapp bredvid. “Fullt” utan
handling var precis problemet README beskriver.

### 5.2 Minnet (brain)

```
 41 minnen · 12 använda / 30 d              [ kompaktera ]  [ rensa ]

 sort        innehåll                              bruk   färskhet
 ─────────────────────────────────────────────────────────────────
 preferens   vill ha korta svar                      9    ● färsk
 semantisk   GGUF i ~/modeller/gguf, 3,2 GB          7    ● färsk
 procedure   /tune skriver config.toml               4    ◐ 21 d
 episodisk   felsökte port 8080 2026-11-27           1    ○ 74 d
```

- **Färskhet** = half-life som mättnad (● ◐ ○), inte ett rått datum.
- **Prune** kräver explicit val: “dessa 6 är gamla och aldrig återkallade” —
  med radererna synliga, aldrig bara en siffra.

### 5.3 Journalen

```
 [ fråga ]  vad sa Dana i mars           källor: ✉  ✓  ◔  ⌚  ⚠
 ──────────────────────────────────────────────────────────────
 12 mar  Dana Lind  ✉  Vad gäller API-nyckeln?     [person] [agenda]
 12 mar  Dana Lind  ⌚  4:12 in, 6 min
  4 mar  Dana Lind  ✉  (SMS) Kan du kolla deploy?
```

| Symbol | Källa |
| --- | --- |
| ✉ | Mail / SMS |
| ✓ | Kalender |
| ◔ | Påminnelser |
| ⌚ | Samtal |
| ⚠ | Saknad behörighet |

Klick på **⚠** förklarar att det är **`.venv/bin/python`** som behöver Full
Disk Access — inte Terminal.app. (README:s klassiska förväxling.)

Journalen är ett **register**: ingen decay-grafik, ingen “färskhetspuls”.

### 5.4 Eval · Tuning · Evolve

```
 Eval   13/14  (93 %)                         [ kör om ]   ~12 s
   ✗  “fri disk” → shell(df -h) förväntat               [ → prompt ]

 Tuning   5 nycklar · 12 försök/nyckel        [ kör ]
   model.n_ctx  8 192 → 16 384
   26,1 → 26,3 tok/s   +0,8 %     ej antaget (krav ≥ 2 %)

 Evolve   aktiv v2 · 14/14        [ historik ]  [ rulla till v1 ]
   v2  14/14  ← aktiv
   v1  10/14  seed
```

> Tunern får **aldrig** se ut som en lyckad grön knapp. Under 2 % marginal =
> oförändrad, med procenten kvar — annars lär sig användaren att `/tune`
> “förbättrar” allt.

---

## 6. Designsystem

### Färg

Neutralt mörkt. **En** accent för interaktion. Övrig färg = tillstånd.

| Token | Swatch | Hex | Användning |
| --- | :---: | --- | --- |
| `bg` | ⬛ | `#101114` | Appyta |
| `surface` | ⬛ | `#17191d` | Kort, panel |
| `surface-2` | ⬛ | `#1e2126` | Verktygsutdata (indrag) |
| `line` | ⬛ | `#2a2e35` | Avgränsare |
| `text` | ⬜ | `#e7e8ea` | Prosa |
| `text-dim` | ⬜ | `#9aa0a8` | Metadata, notiser |
| `accent` | 🟧 | `#e0a86a` | Fokus, val, caret |
| `ok` | 🟩 | `#6fbf73` | `OK` |
| `warn` | 🟨 | `#d9a441` | `UNCONFIRMED`, `CAPPED`, saknad behörighet |
| `danger` | 🟥 | `#d9605a` | `FAILED`, `DECLINED`, `BLOCKED` |
| `info` | 🟦 | `#6aa6e0` | Journal, länkar |

```css
:root {
  --bg: #101114;
  --surface: #17191d;
  --surface-2: #1e2126;
  --line: #2a2e35;
  --text: #e7e8ea;
  --text-dim: #9aa0a8;
  --accent: #e0a86a;
  --ok: #6fbf73;
  --warn: #d9a441;
  --danger: #d9605a;
  --info: #6aa6e0;
  --radius-card: 6px;
  --radius-chip: 3px;
  --space: 4px; /* 4 8 12 16 24 32 */
}
```

### Typografi

| Roll | Stack | Storlek | Övrigt |
| --- | --- | --- | --- |
| UI | `-apple-system, "Segoe UI", system-ui, sans-serif` | — | **Ingen** webbfont |
| Samtalsprosa | samma | 15 px | line-height 1.6 · max ~72 ch |
| Kod / tool / siffror | `ui-monospace, SFMono-Regular, Menlo, monospace` | 13 px | `font-variant-numeric: tabular-nums` |

### Skala & form

- Bas **4 px**: 4 / 8 / 12 / 16 / 24 / 32  
- Radie: **6 px** kort · **3 px** brickor  
- **Inga skuggor** — separation via `line` + ytnivå (färre omritningar)

### Tillståndsbrickor

Fast bredd. Versalt litet ord — **samma vokabulär som `audit.jsonl`**:

`OK` · `FAILED` · `BLOCKED` · `DECLINED` · `UNCONFIRMED` · `TIMEOUT` · `CAPPED`

### Rörelse

| Vad | Hur |
| --- | --- |
| Streaming-caret | Pulsblock · `prefers-reduced-motion` → statisk |
| Kort-expansion | 120 ms höjd |
| Statuspanel | **aldrig** animerad |

### Tangentkarta (CLI-paritet)

| Tangent | Handling |
| --- | --- |
| ⏎ | Skicka |
| ⇥ / → | Acceptera ghost |
| Ctrl-C | Avbryt tur (request dör; llama-server behåller plats) |
| Ctrl-K / `/` | Kommandopalett |
| Ctrl-Y | Kopiera senaste svar / markering |
| Ctrl-Q | Avsluta session (distillera) |
| PgUp / PgDn · Home / End | Scroll / ytterlägen |
| F2 | Fokusera prompten |

---

## 7. Bekräftelsedialogen (`shell_confirm`)

`shell_confirm = true` är systemets **enda** riktiga grind. UI:t är ett
*beslut*, inte en toast.

```
┌────────────────────────────────────────────────────────┐
│  Kör detta kommando?                                   │
│                                                        │
│  rm -rf ~/Downloads/old                                │
│                                                        │
│  katalog: /Users/johan              tidigare: nej      │
│                                                        │
│  [  Kör  ]          [ Neka ]     Kör alltid i session  │
└────────────────────────────────────────────────────────┘
```

| Detalj | Regel |
| --- | --- |
| **Kör alltid i denna session** | Nedtonad · nollställs vid reload |
| **Neka** | Kort → `DECLINED` · utdata → `NOT RUN` · aldrig tyst |
| Escape / bakgrund | Samma som Neka |

---

## 8. Teknisk ram

### Topologi

```mermaid
flowchart LR
  B[Webbläsare SPA] -->|token + Origin| W[Lokal webbserver 127.0.0.1]
  W --> A[Samma Agent / Runtime]
  A --> L[llama-server]
  A --> D["~/.hauhau"]
```

Statisk SPA från samma process som äger agenten. Ingen moln-proxy.

### Säkerhet (måste finnas i designen)

1. **Sessionstoken** genereras vid start, injiceras i sidan. Varje request
   kräver token + giltig `Origin`. Utan det är `shell_confirm` teater —
   vilken flik som helst kan nå localhost.
2. **Inga sidoeffekter på GET.** `/sync`, `/tune`, `/evolve`, `/undo` = **POST**
   med explicit body.

### Händelseström (SSE)

**Huvudkanal (en tur)**

```
turn.start
  → delta{text}          # klient: max 50 ms mellan paint
  → tool.call{id,name,args}
  → tool.result{id,status,stdout,elapsed}
turn.end{usage,finish_reason}
```

**Sidokanal**

| Event | Innehåll |
| --- | --- |
| `status` | model, ctx, state, tok_s |
| `confirm.request` | shell-bekräftelse |
| `notice` | kind, text |
| `audit.append` | rad |

Alla events bär `seq` så en tappad anslutning kan återupptas utan full replay.

### Prestandabudget (M1 Air)

| Mått | Budget |
| --- | --- |
| First meaningful paint | &lt; 300 ms |
| Streaming update | ≤ 4 ms / frame |
| Markdown re-parse | ≤ 5 / s |
| Virtualisering | från ~200 block |
| Fonts / CSS-in-JS per token | **förbjudet** |

---

## 9. Tillgänglighet

| Krav | Detalj |
| --- | --- |
| Live region | `aria-live="polite"` — annonsera **bara** vid `turn.end` och `tool.result` (inte varje token) |
| Status | Text + färg + form — aldrig enbart färg |
| Fokus | 2 px `accent`, `outline-offset: 2` · aldrig `outline: none` |
| Kontrast | text / text-dim ≥ **4,5:1** mot bg, surface, surface-2 · accent-fokus ≥ **3:1** |
| Kort | Tab-ordning · ⏎ / Space expanderar |

---

## 10. Brytpunkter

| Bredd | Layout |
| --- | --- |
| **≥ 1280 px** | Samtal + fast statuspanel (**320 px**) |
| **960–1279 px** | Status → kompakt remsa (5 siffror); insikt = helskärm via palett |
| **&lt; 960 px** | Endast samtal · statusrad ≤ **40 px** (modell · state · tok/s) |

---

## Nästa steg (när implementationen börjar)

1. Minimal SPA-shell + token-gate på `127.0.0.1`
2. SSE-bridge mot befintlig agent-loop (reuse, ingen ny runtime)
3. Sessionsvy med tre blocktyper + statuspanel
4. `/context`-insikt med åtgärdsknappar
5. `shell_confirm`-dialog med `DECLINED` / `NOT RUN`

*Detta dokument är design only — ingen runtime-kod laddar det.*
