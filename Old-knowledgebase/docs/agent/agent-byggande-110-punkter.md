# Att bygga en så bra och effektiv agent som möjligt — 110 punkter

Deep research-sammanställning (feb 2026) med saker att lära sig och verktyg som
finns, med extra vikt på lokal agent (llama.cpp, liten modell, macOS) eftersom
det är HauHaus profil. Källor finns länkade i punkterna.

---

## A. Grunder — arkitektur och mönster (läs först)

1. **"Behöver du en agent?"** Anthrics princip: börja med enklaste lösningen
   (enskild LLM-call → workflow → agent). Agenter är för öppna uppgifter där
   antal steg inte går att förutsäga; annars räcker fast workflow.
   [Building Effective Agents](https://www.anthropic.com/research/building-effective-agents)
2. **Lär dig de fem workflow-mönstren**: prompt chaining (dela i fasta steg),
   routing (klassa och skicka till specialiserad väg), parallelisering (flera
   oberoende calls samtidigt), orchestrator-workers (en planerare delegerar),
   evaluator-optimizer (en modell granskar den andra). Samma länk som ovan.
3. **Komplexitet är en kostnad, inte en feature**: lägg bara till orkestrering
   när mätbar prestanda förbättras. Varje lager ökar latens, felytor och
   felsökningskostnad.
4. **Agent-loopen är kärnan**: modell → tool call → verktyg kör → resultat
   tillbaka → modell igen, tills uppgiften är klar. Lär dig villkoren som
   avslutar loopen (klart, max-steg, avbrott, upprepningsskydd).
5. **ReAct** (Reason + Act): modellen tänker högt, anropar verktyg, observerar
   och upprepar. Standardmönstret som native tool calling ersatt med
   "thinking" + tool calls — men principen är densamma.
6. **Plan-and-execute**: separat planeringsfas som producerar en lista, sedan
   utförande steg för steg. Bra för långa uppgifter; planen gör återstart
   efter fel billig.
7. **Reflexion / self-critique**: agenten reflekterar över misslyckade försök
   och bättre sig nästa runda. Kostar extra calls men löser svåra grenfall.
8. **Evaluator-optimizer för kod**: en modell skriver, en annan (eller samma
   i ny roll) granskar diffen innan den levereras. Ger mätbart färre fel.
9. **Konsensus-/flergångsmönster**: kör samma uppgift k gånger och jämför
   (pass^k i tau2-bench mäter exakt detta). En agent som lyckas 1 av 5 gångar
   är inte färdig.
10. **Fasindelad utredning** ("phased investigation"): bredd → djup → verifiering
    → syntes. Lär dig från [produktionserfarenheter](https://pub.towardsai.net/agent-workflow-patterns-beyond-anthropics-playbook-1bd76a48d63d).
11. **En sak i taget**: verktyg som gör EN sak väl slår megaverktyg med flaggor.
    LLM:er väljer fel bland 10 parametrar; de väljer rätt mellan 3 verktyg.
12. **Idempotens**: designa verktyg så att samma call två gånger inte förstör.
    HauHaus repeat-skydd (samma call + samma argument → vägra) är rätt mönster.

## B. Context engineering (den viktigaste nya disciplinen)

13. **Kontext är en ändlig resurs med "attention budget"**: allt du stoppar in
    konkurrerar om modellens fokus. [Anthropic om context engineering](https://www.anthropic.com/research/effective-context-engineering-for-ai-agents).
14. **Minimal set av högkvalitativa tokens slår "så mycket som möjligt"** —
    curera, samla inte. Ta bort gamla tool-resultat, döda filinnehåll och upprepningar.
15. **Strukturera kontextet**: instruktioner → begränsningar → fakta/bevis →
    exempel. Rubriker och gruppering; viktigast överst; kort återkapitulering
    sist. [Praktisk guide](https://neo4j.com/blog/agentic-ai/what-is-context-engineering).
16. **Få exemplet rätt i stället för tio regler**: few-shot-exempel slår
    uttömmande kantfallslistor — särskilt för små modeller.
17. **Fyra operationer på kontext**: write (spara utanför fönstret), select
    (hämta det som behövs), compress (sammanfatta historik), isolate (dela upp
    mellan agenter). Samma länk som punkt 13.
18. **Context rot**: prestanda sjunker med fyllnad även under gränsen. Komprimera
    proaktivt (HauHau gör detta redan med summering — mät när den triggas).
19. **Komprimering med förlust är okej om det mäts**: behåll beslut + verktygs-
    resultat, kassera prosa. Verifiera med evals att komprimering inte sänker
    träffsäkerheten.
20. **Prompt-position betyder något**: små modeller tappar instruktioner mitt i
    långa kontexter ("lost in the middle"). Kritiska regler först och sist.
21. **Systemprompt som kontrakt**: beskriv vad agenten är, vilka verktyg som
    finns, när den ska stanna och fråga i stället för att gissa.
22. **Progressive disclosure** för all statisk kunskap: metadata i prompten,
    detaljer på begäran (se Agent Skills, punkt 63). HauHau implementerar detta
    redan i skills.py — läs deras motivering, den är bra.

## C. Verktygsdesign (tool use)

23. **Beskriv verktyg för en ny kollega, inte för en kompilator**: namn, vad den
    gör, när den ska användas, när INTE, exempel på anrop. Tokenbudget per
    beskrivning: ca 100–300.
24. **Felmeddelanden är prompt engineering**: ett verktygsfel ska tala om för
    modellen hur den ska försöka igen ("filen finns inte; lista katalogen först").
25. **Returnera markdown/struktur, inte rå-JSON-blobbar**: modeller läser
    formaterad text bättre; spara rådata på disk och ge en sammanfattning + sökväg.
26. **Paginera och begränsa**: verktyg som kan returnera megabyte måste ha
    gränser (head, offset, max-lines) annars spränger de kontexten.
27. **Låt verktyg bekräfta farliga operationer i verktygsgränssnittet** —
    separation av "kan göra" och "får göra" (HauHaus shell_confirm är en sådan
    bryta; gör den per-verktyg, inte global).
28. **Tool choice-parametrar**: "auto" vs "required" vs "none" — tvinga verktyg
    vid fact-frågor ("en skill säger hur, bara ett tool call säger vad").
29. **Parallella tool calls**: låt modellen batcha oberoende anrop i samma
    svar; kör dem samtidigt (Promise.all-settanalog: allSettled, inte all).
30. **Verktygs-namespace och namngivning**: prefix per domän (files_, shell_,
    memory_) gör att små modeller väljer rätt oftare.
31. **Mät verktygsframgång per verktyg**: andel anrop som misslyckas, andel som
    upprepas, medeltid. Dåliga verktygsbeskrivningar syns direkt i siffrorna.

## D. Minne (memory)

32. **Skillnad på kontext och minne**: kontext är vad modellen ser nu; minne är
    det som överlever. Lär dig de tre typerna: episodiskt (sessioner/händelser),
    semantiskt (fakta om användaren), procedurellt (skills/lektioner).
33. **Mem0** — poppulärt open source-minneslager: extraherar och uppdaterar
    fakta asynkront, drop-in API. Bra när agenten ska komma ihåg användaren.
    [Jämförelse](https://www.digitalapplied.com/blog/open-source-agent-memory-mem0-letta-zep-compared).
34. **Letta (MemGPT)** — agenten hanterar sitt eget minne som editable memory
    blocks i kontextet; self-editing memory för långvariga agenter. Samma länk.
35. **Zep / Graphiti** — temporal kunskapsgraf med giltighetstider ("fakta X gällde
    tills Y"); bäst när fakta ändras över tid och du behöver spårbarhet.
36. **Välj efter behov**: enskild användare → Mem0; fakta-livscykel + audit → Zep;
    autonom agent med lång horisont → Letta. [Väljartikel](https://coworker.ai/blog/mem0-vs-zep-vs-letta).
37. **Enkelhet vinner ofta**: HauHaus brain (SQLite + FTS5 + embeddings) täcker
    90 % av lokala behov utan ny infrastruktur — bygg inte in ett minnes-API för
    att det är modernt; mät först vad minnet faktiskt återvinner.
38. **Minnesinjektion ska vara billig och stabil**: cach kontextblocket, räkna om
    vid förändring (HauHau gör exakt detta i `_memory_context` — bra mönster för
    prefix-cache-träffar).
39. **Glöming är en funktion**: poängsätt och gallra minnen (ålder × användning);
    annars växer kontextblocket tills det kväver prompten.
40. **Lär dig från Voyager**: färdigheter sparade som körbar kod i ett bibliotek
    gav 3,3× mer unika föremål än embeddings-only-minne — procedurellt minne som
    kan återanvändas slår narrativt minne. [Pappersgenomgång](https://towardsdatascience.com/tool-use-agents-and-the-voyager-paper-5a0e548f8b38).

## E. Kunskap / RAG

41. **Embedded vektordatabaser för lokal agent** (jämförelse 2026):
    [tier-lista](https://www.recal.so/blog/local-vector-database-rag-tier-list-2026) —
    LanceDB (S-tier: inbäddad, ANN, hybrid), sqlite-vec (A: lättast, bruten-force),
    Chroma (A: HNSW, kräver minne).
42. **sqlite-vec passar HauHau**: redan SQLite-baserad brain, ingen server, In
    Python via pip; byt till LanceDB först när antalet vektorer överstiger
    hundratusentals.
43. **Hybrid sökning (BM25 + vektor) slår ren vektorsökning** för kod och
    dokument med unika namn — FTS5 + vektorer tillsammans, som HauHau redan har.
44. **Chunking spelar roll**: semantiska chunkar (funktioner, rubriker) slår
    fasta 512-token-block för kod; testa alltid chunking som en eval-parameter.
45. **Reranking är ofta den billigaste vinsten**: hämta 50, reranka till 5 med
    en liten cross-encoder — bättre träff än större k.
46. **Lär dig citation discipline**: agenten ska kunna säga var ett påstående
    kommer ifrån (sökväg + rad) — gör det till krav i verktygens utdataformat.

## F. Protokoll och standarder

47. **Model Context Protocol (MCP)** — öppen standard för att koppla verktyg/
    datakällor till agenter; ~2000 servrar i registret (2025). Läs
    [spec-årsöversikten](https://blog.modelcontextprotocol.io/posts/2025-11-25-first-mcp-anniversary).
48. **MCP-klient i din agent = gratis ekosystem**: implementera klient-sidan
    (tools/list, tools/call) så får HauHau tusentals färdiga verktyg.
49. **MCP-säkerhet är ditt ansvar som klient**: validera servers, kör dem med
    minsta privilegium, lita inte på verktygsbeskrivningar från tredje part
    (prompt injection via verktygsbeskrivningar är en känd attackvektor).
50. **A2A (Agent-to-Agent-protokollet)** för kommunikation mellan separata
    agenter — lär dig när det passar: autonoma, fjärr-agenter, inte samma
    process.
51. **Agent Skills-standard** ([agentskills.io](https://agentskills.io)): SKILL.md
    med YAML-frontmatter, tre nivåer av disclosure (~100 tok metadata → body →
    referensfiler). HauHau följer den redan.
52. **Färdigheter ska vara under 500 rader**; flytta detaljer till referensfiler
    i samma mapp ([Microsofts riktlinje](https://learn.microsoft.com/en-us/agent-framework/agents/skills)).

## G. Orkestrering och sub-agenter

53. **Sub-agent-isolering är lösningen på context rot**: varje sub-agent får ett
    eget, smalt kontextfönster och rapporterar bara slutresultatet tillbaka.
    [Genomgång](https://usewire.io/blog/sub-agent-context-isolation-fixes-context-rot).
54. **Trelagers-modellen för kontext i multi-agent**: Root (uppdrag) → Agent
    (roll + verktyg) → Package (uppgiftsspecifikt). [Mönster](https://understandingdata.com/posts/sub-agent-context-hierarchy).
55. **En koordinator äger routing, loggning, återhämtning och syntes** — om två
    agenter orkestrerar blir felfelsökning omöjlig.
56. **Parallellisera oberoende sub-agenter** (sökning, granskning, tester) men
    serialisera beroenden. Kostnaden för en sub-agent är låg; kontexten är
    dyrbart.
57. **Lär dig när multi-agent är fel**: om uppgiften ryms i ett kontextfönster
    med marginal vinner enkla loopen på latens och enkelhet.

## H. Ramverk (och varför man ofta ska skippa dem)

58. **LangGraph** — graf-baserad orkestrering med checkpointing vid varje nod
    (pause/resume, tidstravel). Starkast kontroll, högst komplexitet.
    [Jämförelse](https://langfuse.com/blog/2025-03-19-ai-agent-comparison).
59. **OpenAI Agents SDK** — modell-driven loop, handoffs, guardrails inbyggt;
    enkel men mindre kontrollerbar. Samma länk.
60. **PydanticAI** — typsäkra agenter, pydantic-validering av tool args; bra
    när du vill ha debuggbarhet och typer i Python.
61. **CrewAI** — rollbaserade team (researcher/writer/reviewer); snabb prototyp,
    mindre kontroll över exekveringsflödet.
62. **Microsoft Agent Framework / AutoGen(AG2)** — multi-agent-konversationer;
    tungvikt för forskning och komplexa flöden.
63. **smolagents (HF)** — CodeAgent-paradigmet: agenten skriver Python-kod som
    sitt "verktygsspråk" i stället för JSON-calls; färre LLM-calls för
    beräkningsintensiva uppgifter. Lär dig konceptet även om du inte byter.
64. **Anthrics råd gäller fortfarande**: "many patterns can be implemented in a
    few lines of code" — HauHaus egen loop (agent.py, 700 rader) är rimlig;
    ramverksbytet ger bara värde när behovet (checkpointing, multi-agent,
    pausbarhet) är på riktigt. [Källa](https://www.speakeasy.com/blog/ai-agent-framework-comparison).

## I. Utvärdering och benchmarks

65. **Execution-based verification är standarden**: tau-bench kontrollerar
    databastillstånd, SWE-bench kör testsviten, GAIA jämför mot referenssvar.
    En benchmark som bara LLM-judge:ar svar är svag.
    [Genomgång](https://prefactor.tech/learn/agent-benchmarks).
66. **tau-bench / tau2-bench**: verktyg + användarinteraktion i domäner
    (kundtjänst); pass^k mäter tillförlitlighet över upprepningar — bygg samma
    idé i HauHaus `/eval`.
67. **SWE-bench (Verified/Lite)**: riktiga GitHub-issues; svåraste realistiska
    testet för kodagenter. Kör en undersätt med lokal modell för att få en
    ärlig baslinje.
68. **GAIA**: verkliga frågor som kräver resonemang + verktyg + webbsökning;
    466 frågor, bra "allmän agent"-mått.
69. **OSWorld / WebArena / BrowseComp**: GUI-agenter respektive webbsök-agenter
    — användbara referenser om HauHau utökas till webbläsarverktyg.
70. **AgentBench**: bred åttabenck-uppsättning; bra för att hitta svaga ben.
71. **Bygg din egen regressionseval (smallest loop)**: 20–50 verkliga uppgifter
    + exakt förväntat beteende; kör vid varje prompt-/verktygsändring. HauHaus
    `/eval` och evolve/suite.py är redan rätt skelett — expandera fallmängden.
72. **LLM-as-judge kräver kalibrering**: ge domaren rubrik, referenssvar och
    tvinga fram motivering; validera domaren mot mänskliga bedömningar.
73. **Mät pass@1 OCH pass^k**: en engångsträff ljuger om uppgiften är svår.
74. **Evals i CI**: kör evalsuiten på varje PR till agentens prompt-/verktygs-
    kod, samma sätt som unit tests (HauHau har redan 810 unit tests — evals är
    den saknade halvan).

## J. Observability och felsökning

75. **Tracing är ett krav, inte en lyx**: spela in varje turn (prompt, tool
    calls, resultat, tokenantal, latens) strukturerat — annars kan du inte
    svara på "varför svarade den fel igår?".
76. **Langfuse** — open source, self-hostable observability med traces, prompt-
    management och evals; bästa valet för lokal/privat data.
    [Jämförelse](https://www.confidentai.com/knowledge-base/compare/top-arize-ai-alternatives-and-competitors-compared).
77. **Arize Phoenix** — open source, starkt på OpenTelemetry GenAI-semantik.
78. **LangSmith** — smidigast om du redan sitter i LangChain-ekosystemet.
79. **OpenTelemetry GenAI-konventioner** (span-attribut för gen_ai.*): lär dig
    dem så är tracingen portabel mellan verktyg.
80. **Logga token-ekonomi per turn och per verktyg** — dyra turns är oftast
    kontextsprängning, inte modellfelfel.
81. **HauHau har redan audit.py + journal.py**: utöka med en OpenTelemetry-export
    i stället för att bygga nytt schema, så kan du välja frontend senare.
82. **Spara misslyckade tool calls separat och granska dem veckovis** — det är
    där nästa förbättring oftast gömmer sig (HauHau räknar skipped_repeats:
    logga dem med orsak).

## K. Säkerhet och guardrails

83. **Prompt injection är hotbilden nummer ett för verktygsagenter**: varje text
    från omvärlden (webbsidor, mejl, filer) är potentiellt instruktioner.
    Lär dig injektionsmönstren (direct/indirect, tool-poisoning).
84. **Privilegium-skiktning**: minst farliga verktyg auto; farliga (shell,
    skrivningar utanför workspace) kräver konfirmation; oåterkalleliga (skicka
    mejl, push, rm -rf) kräver alltid mänskligt OK — oavsett modellkvalitet.
85. **NeMo Guardrails** (NVIDIA) — programmbar middleware: in-/utmatnings-
    moderering, fact-check, jailbreak-detektion, topical rails.
    [GitHub](https://github.com/NVIDIA-NeMo/Guardrails).
86. **Guardrails AI / Instructor-baserade validators** — schemavalidering och
    retry-loopar på utmatning; bra komplement till grammatik-begränsning.
87. **Sandboxing för modellgenererad kod**: Docker delar kernel — för produktion
    krävs microVM (Firecracker/Kata) eller gVisor; lokalt räcker Docker +
    nätverksisolering för de flesta threat models.
    [Genomgång](https://www.augmentcode.com/guides/agent-execution-sandbox).
88. **macOS-specifikt (HauHau)**: Seatbelt (sandbox-exec) kan begränsa shell-
    verktyget utan Docker; kombinera med TCC-grant-lista (Automation-permission
    per app, som app-actions-skillen redan dokumenterar).
89. **Injektion via data→verktygskedjan**: en webbsida som agenten läser kan
    styra nästa tool call. Mitigera med "untrusted content"-märkning i kontextet
    och krav på konfirmation när sådan data påverkar farliga anrop.
90. **Hemligheter**: aldrig API-nycklar i journal/brain/sessions; separera
    konfig (användaräger) från innehåll (modellen ser det).

## L. Lokal modell — prestanda och pålitlighet (HauHau-kärna)

91. **Kapacitet slår precision för function calling**: 8B@4-bit beter sig bättre
    i agentloopar än 3B@8-bit; moderna 4-bit quants bevarar tool-calling om
    träningen innehöll det (xLAM-style). [Erfarenhetsrapport](https://medium.com/@alexanderyegorov_67403/quantizing-an-8b-function-calling-model-so-it-actually-fits-on-my-rtx-3060-1e71a13fce27).
92. **Men 4-bit är inte gratis i långa kontexter**: kvantiseringsförlust ökar
    med kontextlängd, särskilt om attention-lagren kvantiserats — håll attention
    i högre precision (se HN-diskussionen i samma sökträff).
93. **MLX är snabbare än llama.cpp på Apple Silicon för korta kontexter**:
    mätningar visar 20–90 % beroende på modellstorlek (Qwen3-serien), och MoE-
    modeller gynnas mest (3× på Qwen3-Coder-30B-A3B).
    [Benchmarkguide](https://blog.starmorph.com/blog/apple-silicon-llm-inference-optimization-guide),
    [akademisk jämförelse](https://arxiv.org/pdf/2511.05502).
94. **Men llama.cpp har bättre agentfunktioner**: MoE? testa MLX-servrarna
    (mlx-lm server är OpenAI-kompatibel); standard? llama.cpp vinner på
    stabilitet, grammar-stöd och verktygsekosystem. HauHaus abstraktion
    (configbar llama_server) gör A/B-tester billiga.
95. **Grammar-constrained decoding (GBNF/JSON-schema)**: ogiltiga tokens maskas
    i samplern — 100 % schema-giltig utmatning till 5–15 % throughput-kostnad.
    Använd `--json-schema` eller `response_format.json_schema` för tool calls.
    [Guide](https://localaimaster.com/blog/json-mode-grammars-guide).
96. **Validera ändå**: grammatik garanterar *formen*, inte *innehållet* — kör
    pydantic/JSON-schema-validering + semantisk kontroll efteråt (okända
    verktygsnamn, fel argumenttyper får fortfarande igenom).
97. **llama-server-flaggor som spelar roll**: -fa (flash attention), -c
    (kontext), -np (slots), cache-reuse för prefix-cache, --mlock, Metal-lager.
    HauHaus profiler (8k ctx, 4 trådar, full Metal) är utgångspunkt — A/B-testa
    med /perf.
98. **Prefix caching är den största gratisvinsten för agentloopar**: systemprompt
    + skillindex + historikbyte är identiska mellan turns; håll prompt-prefix
    stabilt (ändra inte ordning/innehåll mellan anrop) — HauHaus minnescache
    (punkt 38) finns för exakt detta.
99. **Speculative decoding**: liten draft-modell + stor target ger 1,5–2,5× på
    CPU-gränsen hårdvara; testa när två modeller redan finns i minnet.
100. **KV-cache-kvantisering (FP8/Q8)**: halverar cacheminnet och gör längre
     kontext möjlig i 8 GB enhetligt minne; mät kvalitetsförlusten på din eval.
101. **Håll diskussionen model-agnostic**: HauHau körs mot vilken OpenAI-
     kompatibel server som helst — mät Qwen3-8B/14B, Llama-3.x-8B, Hermes och
     GLM-4-Air på /eval och låt siffrorna välja, inte rykten.

## M. Kodagent-specifika mönster (närmast HauHaus användning)

102. **Diff-baserad redigering**: låt agenten visa diff innan apply; misslyckade
     fuzzy-matchningar ska ge felmeddelande med närmaste träff.
103. **Läs-före-skriv**: verktyget edit bör kräva att target-filen lästs i
     sessionen (HauHau følger detta i files.py) — förhindrar redigering i blindo.
104. **Snapshot före mutation**: O_EXCL-snapshot (som files.py gör) gör varje
     skrivning återställbar; utöka till en per-session snapshot-träd.
105. **Test-first-nudge**: när agenten ändrar kod, nudge:a den att köra närmaste
     testflier — den inbyggda self-review-skillen implementerar detta.
106. **Kompilerings-gate**: py_compile före varje "klar"-påstående är den
     billigaste kvalitetskontrollen som finns.
107. **Git som verktyg**: ge agenten begränsad git (diff, log, status, add,
     commit) men kräv konfirmation för push/reset — blast radius-klassning.

## N. Lärande och självförbättring

108. **Post-session-reflektion**: efter varje session, extrahera 1–3 lektioner
     ("när X, gör Y") till procedurellt minne — HauHaus distillering i brain/
     är detta mönster; gör det till en rutin med dedup.
109. **Skill-självskrivning**: låt agenten föreslå ny skill när samma procedur
     ombeds 3+ gånger (manuell godkännande, aldrig auto — se säkerhetspunkten).
110. **Hill-climbing på prompter är redo** (evolve/tune.py): nästa steg är
     genpool över promptvarianter + eval som fitness — men sätt tak på
     tokenbudget per natt och kräv att varje vinnarvariant slår baslinjen med
     statistisk marginal.

---

## O. Bilaga: 10 prestandahack för agentens egen Python

Efter JetBrains/PyCharms artikel [10 Smart Performance Hacks for Faster Python
Code](https://blog.jetbrains.com/pycharm/2025/11/10-smart-performance-hacks-for-faster-python-code/)
(Dido Grigorov, med benchmarkmätningar). Dessa handlar om agentens *eget* Python —
en tokensnål agent som själv är långsam väntar i onödan mellan varje verktyg.
Relevans för HauHaus heta vägar (agentloopen, verktygskörning, brain-sökning)
är markerad.

- **O1. Sets för medlemskapstest** — `x in lista` är O(n), `x in set` är O(1).
  Direkt relevant: HauHaus denylist i `tools/shell.py`, `_failed_calls`-nycklar
  och skill-dedup (`seen`-set i `skills.py` gör redan rätt — lås mönstret).
- **O2. Undvik onödiga kopior** — att kopiera stora listor/dicts kostar tid och
  minne; skicka referenser, bygg nya strukturer bara när det behövs. Relevant i
  historiktrimningen i `agent.py` (kopiera inte hela messages-listan per tur).
- **O3. `__slots__` för minneseffektivitet** — klasser utan `__slots__` bär en
  dict per instans. Kandidat: de många små dataklasserna i verktygs- och
  kontextlagren; mät med `pympler` eller `sys.getsizeof` först.
- **O4. `math`-funktioner i stället för operatorer i heta loopar** — C-implementerade
  `math.*` slår Python-aritmetik i tight loopar. Mindre relevant för en
  I/O-bunden agent, men viktigt i `brain/embed.py`-liknande vektormatematik.
- **O5. Förallokera med känd storlek** — bygg listor/strängar med känd längd
  direkt i stället för att `append`/konkatenera i loopar; strängbygge via
  `''.join` är det klassiska fallet. Relevant för prompt-byggarna i `agent.py`.
- **O6. Undvik exception handling i heta loopar** — try/except per iteration
  kostar även när inget kastas i CPython < 3.11; flytta ut ur loopen. HauHaus
  "en trasig brain.db får inte bryta turen"-mönster är rätt på tur-nivå, fel
  inne i en loop över 10 000 rader.
- **O7. Lokala funktioner för upprepad logik** — lokala variabler/funktioner
  slås upp snabbare än globala/attributkedjor; bind `self.method` till en lokal
  före en tight loop. Mikrooptimering: gör bara i profilerad het väg.
- **O8. `itertools` för kombinatorik** — C-implementerade `combinations`,
  `groupby`, `chain` i stället för handskrivna nästlade loopar.
- **O9. `bisect` för sorterade listor** — O(log n) insättning/sökning i sorterade
  data i stället för O(n) linjär genomsökning. Kandidat: tokenbudget- och
  prioriteringslistor i kontexttrimningen.
- **O10. Undvik upprepade funktionsanrop i loopar** — lyft invarianta anrop ur
  loopen (`for x in items: if x in allowed_set` i stället för att anropa en
  funktion som bygger `allowed_set` varje varv). Relevant överallt i verktygs-
  lagret.

Artikelns ram är också läran: profilera först (`cProfile`, pyinstrument),
optimera bara den heta vägen, och offra aldrig läsbarhet för en vinst du inte
mätt. Samma disciplin som evals-först för promptar: mät före och efter.

---

### Källor (huvudsakliga)

- Anthropic: [Building Effective Agents](https://www.anthropic.com/research/building-effective-agents), [Effective Context Engineering](https://www.anthropic.com/research/effective-context-engineering-for-ai-agents)
- [Langfuse: ramverksjämförelse](https://langfuse.com/blog/2025-03-19-ai-agent-comparison), [Speakeasy: ramverksval 2026](https://www.speakeasy.com/blog/ai-agent-framework-comparison)
- [Prefactor: agentbenchmarks](https://prefactor.tech/learn/agent-benchmarks), [HoneyHive: benchmarks explained](https://www.honeyhive.ai/learn/agent-benchmarks)
- [MCP-bloggen: ett år av MCP](https://blog.modelcontextprotocol.io/posts/2025-11-25-first-mcp-anniversary), [Agent Skills](https://agentskills.io), [Claude Platform: skill-nivåer](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview)
- [Minne: Mem0 vs Letta vs Zep](https://www.digitalapplied.com/blog/open-source-agent-memory-mem0-letta-zep-compared), [Voyager-pappersgenomgång](https://towardsdatascience.com/tool-use-agents-and-the-voyager-paper-5a0e548f8b38)
- [Vektordatabas-tier-lista 2026](https://www.recal.so/blog/local-vector-database-rag-tier-list-2026)
- [MLX vs llama.cpp](https://blog.starmorph.com/blog/apple-silicon-llm-inference-optimization-guide), [arXiv 2511.05502: inferens på Apple Silicon](https://arxiv.org/pdf/2511.05502), [GBNF/JSON-schema-guide](https://localaimaster.com/blog/json-mode-grammars-guide), [KV/quant-tradoffs (HN)](https://news.ycombinator.com/item?id=47865195)
- [NeMo Guardrails](https://github.com/NVIDIA-NeMo/Guardrails), [Sandbox-guide](https://www.augmentcode.com/guides/agent-execution-sandbox), [Sub-agent-isolering](https://usewire.io/blog/sub-agent-context-isolation-fixes-context-rot)
