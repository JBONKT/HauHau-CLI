# Att bli expert på tokensnål agentdesign — 60 punkter att lära sig

Sammanställning (feb 2026) med saker att lära sig, ordnade från fundament till
mästerskap. Extra vikt på lokala modeller med liten kontext (HauHau-profilen),
där tokensnålhet inte är en kostnadsfråga utan en funktionsfråga: 8k kontext
är ~6 sidor text, och varje slösad token tränger ut verktygsresultat.

---

## A. Fundamentet — förstå tokenizern (läs först)

1. **BPE (byte pair encoding)**: tokenizern börjar från bytes och slår upprepade
   gånger ihop det vanligaste grannparet till ett nytt token enligt en fast
   mergestabell. Vanliga ord = 1 token, ovanliga = flera. Läs tiktoken-repot.
2. **Tokens ≠ ord**: engelska ≈ 0,75 ord/token; svenska, kod, JSON och
   unicode-tecken kostar ofta 1,5–3× mer per ord. Din agents kontext är
   anti-snål just när den är svensk + kod + JSON.
3. **Lär dig räkna, inte gissa**: `pip install tiktoken` (eller `llama.cpp`
   tokenizer) och mät varje prompt-del. Expertregel: inga ändringar i promptar
   utan före/efter-token-mätning.
4. **Osynliga tokens är riktiga**: varje mellanslag, radbrytning, indrag och
   skiljetecken är tokens. Formaterad JSON med indrag kan kosta 2× minifierad.
5. **Whitespace-sensitivitet**: kod med 4-mellanslagsindrag kostar mer än tabs;
   markdown-listor kostar per punkt. Vet vad din tokenizer gör med `\n\n`.
6. **Tokens är reversible men inte synliga**: modellen ser token-id:n, inte
   text — udda ordstycken (bas64, long ids) blir många tokens och sämre
   resonemang. Kortfatta id:n, hashar och sökvägar i kontexten.

## B. Mät först — token-ekonomi som disciplin

7. **Lär dig budgettänk**: sätt tokenbudget per slot (systemprompt, verktygs-
   index, historik, aktuellt verktygsresultat, svar). Ett slot-överskridande
   ska synas som en varning, inte upptäckas i efterhand.
8. **Redovisa per turn**: prompt-tokens, completion-tokens, cache-träffar —
   per tur och kumulativt. HauHau samlar redan usage; gör det synligt i /perf.
9. **Definiera KPI:n "tokens per lyckad uppgift"**: inte lägst tokens totalt —
   en agent som sparar tokens men misslyckas är dyrare. Alltid effektivitet ×
   framgång.
10. **Lär dig kostnadskurvan**: inferenskostnad växer kvadratiskt med kontext
    för attention (före KV-cache), linjärt för minnet. Halverad kontext =
    märkbart snabbare och svalare på en M1 Air.
11. **Mät tok/s-förlusten av långa prompts**: prefill av 8k tar sekunder även
    på Metal — tokensnålhet är latensvinst, inte bara minnesvinst.

## C. Promptdesign — varje token ska motivera sig

12. **Instruktioner i imperative, inte hövlighet**: "svara max 3 meningar" inte
    "skulle du kunna vara så snäll och...". Artighet är betald i tokens.
13. **Regler → exempel, när exemplet är kortare**: ett gott few-shot-exempel på
    40 tokens slår ofta en regeltext på 120 — men mät; båda riktningarna kan
    vinna.
14. **Cut the preamble**: systempromptens filosofipassager läses av dig, inte av
    modellen. Behåll endast det som förändrar beteende (verifierat via eval).
15. **Referera, upprepa inte**: "samma regler som ovan" slår omformulering.
    Varje omformulering är en andra chans att bli motsägelsefull.
16. **Svenska vs engelska i prompten**: modellens instruktionsföljd är oftast
    tränad på engelska; skriv systempromptar på engelska (färre tokens, bättre
    följd) och låt svaret vara på användarens språk via en enda regel.
17. **Komprimera verktygsbeskrivningar**: målsättning 60–100 tokens per verktyg;
    flytta detaljer till en skill som laddas vid behov (progressive disclosure).
18. **Undvik negationslistor**: "gör inte X, Y, Z" kostar och ignoreras ofta av
    små modeller — säg vad som SKA göras i stället.

## D. Kontextförvaltning — den stora vinsten

19. **Retrieval slår stuffing**: hämta 5 relevanta rader i stället för att
    klistra in hela filen. DataHub/JFirecrawl-guidearna är eniga: rankad
    hämtning minskar kontext OCH ökar precision.
20. **Lär dig "truncation ladder"**: för verktygsresultat — sammanfattning →
    head/tail → rad-clip → hårdbrytning med "…(N rader klippta, läs med
    read_file offset=X)". Agenten ska alltid veta hur den får resten.
21. **Historik-trimning med urskiljning**: gamla tool-resultat komprimeras till
    ett par rader ("läste X, fann Y"); assistant-prosan kan kortas hårdare än
    de beslut som fattades.
22. **Summarisering triggas av tröskel, inte schema**: komprimera när kontexten
    passerar 60–70 %, inte vid var tur (billigare) — HauHau gör detta; finjustera
    tröskeln med mätning.
23. **Lär dig kontextkomprimering med förlust, mätt**: Anthropic-mönstret
    write/select/compress/isolate — komprimering är okej om evalen visar att
    träffsäkerheten står sig.
24. **Verktygsresultat ska dö snabbt**: ett filinnehåll som lästs i tur 3 behöver
    sällan ligga kvar fullt i tur 15 — byt till referens + offset vid äldre turer.
25. **Deduplicera kontext**: samma filinnehåll, samma felmeddelande, samma
    schemablock ska aldrig finnas två gånger i prompten (lätt händer när
    flera verktyg returnerar överlapp).

## E. Verktygs- och dataformat — dolda tokenbomber

26. **Lär dig formatsiffrorna** (mätt på 100k-postdataset, o200k-tokenizer):
    TOON −40 % vs formaterad JSON; YAML −18 %; minifierad JSON ≈ TOON för
    flacka data; XML sämst (+14 % vs JSON, sämsta förståelsen).
    [TOON-benchmark](https://github.com/toon-format/toon), [formatsjämförelse](https://medium.com/@michael.hannecke/beyond-json-picking-the-right-format-for-llm-pipelines-b65f15f77f7d).
27. **Men verktygs-OUTPUT är inte samma sak som verktygs-INPUT**: för tool
    arguments är kompakt JSON rätt (parserbar, pålitlig); för data DU stoppar i
    prompten vinner TOON/YAML. Blanda inte sammanhangen.
28. **Klipp schemat, inte funktionaliteten**: verktygs-JSON-schema med 30
    egenskaper kostar per tur × antal verktyg. Beskriv i text när typen är
    uppenbar ("path: string, relativt workspace").
29. **Tabellformat för serier**: tidsdata, loggrader och nyckel-värde-listor är
    2–3× billigare som alignad tabell eller CSV än som JSON-objektlista.
30. **Aldrig pretty-print i kontexten**: indenterad XML/JSON till modellen är
    betald stil. Minifiera; behåll radbrytningar bara där de bär struktur.
31. **Lär dig TOON** (Token-Oriented Object Notation): schema deklareras en gång,
    data i tabellform — bäst tokenekonomi för flacka strukturer, med SDK och
    benchmark. Kandidat för HauHaus minnes-/journal-injektion.

## F. Outputkontroll — svaret är också en kostnad

32. **API-parametrar slår instruktioner**: en studie (Srivastava et al., nov
    2025) visade att "tänk max 100 tokens" ignoreras — styr med max_tokens,
    stop-sekvenser och think on/off i stället.
    [Firecrawl-guide](https://www.firecrawl.dev/blog/llm-token-optimization).
33. **max_tokens är också en kvalitetsräls**: en cap på svaret tvingar fram
    koncisitet och förhindrar att en loopande modell bränner slot 1 på prat.
34. **Lär dig stop-sekvenser**: avsluta verktygs-JSON vid `}` i stället för att
    låta modellen prata klart efteråt.
35. **Svar på en rad för lookup-frågor**: instruktionen "svara med enbart
    värdet för faktasökningar" kan halvera output-kostnaden — men kör den via
    eval, små modeller tappar formatering under stress.
36. **Streaming är gratis tokensnålhet i UX**: användaren upplever kort latens
    även när svaret är långt; kombinera med cap för bästa upplevelse.

## G. Cache-arkitektur — tokensnålhet utan att ta bort något

37. **Prompt caching är den största enskilda vinsten**: stabil prefix
    (systemprompt + verktygsdefinitioner) cachelagras; verktygsresultat är
    dynamisk svans. 41–80 % kostnadsreduktion i agenter enligt
    [Zylos Research](https://zylos.ai/research/2026-02-24-prompt-caching-ai-agents-architecture).
38. **Lär dig vad som ogiltigförklarar en prefix-cache**: ändring även mitt i
    prompten invalidear allt efter. Lägg därför variabla delar (datum, minne,
    filistorik) LÅNGT BAK, aldrig i mitten.
39. **Naiv caching kan bli negativ**: att cacha verktygsresultat som ändras var
    tur ger cache-miss + skrivingkostnad varje gång. Regeln: cachestabilt
    först, volatilt sist. Samma källa.
40. **I llama.cpp**: lär dig `--cache-reuse` (prompt-cache-återanvändning),
    keep-alive och varför HauHau håller minnesblocket oförändrat mellan turer
    (se `_memory_context`) — det är prefix-cache-träff designat in i prompten.
41. **Mät cache-hit-raten**: andel prefill-tokens som återanvänds per tur. Under
    ~70 % i en konversationsagent betyder nästan alltid att något variabelt
    ligger för tidigt i prompten.

## H. Modellnivå — när du vill gå på djupet

42. **Lär dig KV-cachen**: nycklar/värden för varje token sparas så attention
    inte räknas om; minnet växer linjärt med kontext (t.ex. ~2,7 GiB vid 32k
    för en stor modell i BF16). Det är därför kort kontext = fler parallella
    sessions.
    [KV-cache-guide](https://www.spheron.network/blog/context-engineering-production-ai-agents-kv-cache-long-context).
43. **KV-cache-kvantisering (FP8/Q8/Q4)**: halverar/pressar ner cacheminnet med
    liten kvalitetsförlust — mätt mot din egen eval, alltid.
44. **RocketKV (ICML 2025)**: tvåstegskomprimering av KV-cachen upp till ~400×
    för långa kontexter — lär dig konceptet även om det ligger före lokal
    hårdvara idag. [AWS-playbook](https://builder.aws.com/content/3FRlppwY0rQsApCRxEksJP0s6hX/the-token-efficiency-playbook-10-methods-to-spend-less-on-llm-inference).
45. **Promptkomprimering med små modeller (LLMLingua-familjen)**: ta bort
    låg-perplexitets-tokens, styrd budget per prompt-del; LLMLingua-2 gör det
    som tokenklassifikation 3–6× snabbare. Bra för RAG-block, farligt för
    instruktioner (där tappar den detaljer).
    [Genomgång](https://www.prompthub.us/blog/compressing-prompts-with-llmlingua-reduce-costs-retain-performance).
46. **Lär dig när komprimering skadar**: LLMLingua utan iterativ komprimering
    föll från 79 → 73 EM i studierna — instruktionsdelen ska komprimeras
    sista/minst. Regeln: fakta-blobbar ja, regler nej.
47. **Destillation i kontext**: låt stor modell skriva den korta prompten som
    får den lilla att göra jobbet ("context distillation") — en engångskostnad
    för en återanvändbar vinst.
48. **Kortare kontext kan slå längre**: flera studier visar att modeller svarar
    BÄTTRE med rankad, smal kontext — tokensnålhet och kvalitet är ofta samma
    medel, inte en avvägning.

## I. Agentloopen — tokensnålhet som beteende

49. **Varje extra loop-varv kostar hela kontexten igen**: den dyraste buggen är
    inte ett stort verktygsresultat utan en onödig omgång. Mät turns per
    uppgift — den siffran är din viktigaste tokensnålhet-KPI.
50. **Fail-fast i verktyg**: ett verktyg som validerar argument och dör på 20
    tokens fel slår ett som kör fel i 30 sekunder och returnerar 2k tokens spår.
51. **Batcha frågor i en tur**: läs tre filer i ett call (eller tre parallella
    calls) i stället för tre turer med tre upprepade prompt-prefix.
52. **Lär dig från HauHaus repeat-skydd**: samma call + samma argument →
    omedelbart "ändra tillvägagångssätt" på en rad — varje hindrad repeat sparar
    en hel tur.
53. **Nudges på en rad, inte stycken**: loopens pekpinnar ("carry it out",
    "svara nu") ska vara token-sköra för de ska sitta kvar i prefix-cachen.
54. **Sessionssammanfattning är en investering**: att summera 40 turer till 300
    tokens återvinner tusentals tokens per tur resten av sessionen — beräkna
    break-even (summeringskostnad ÷ sparade per tur).

## J. Tillämpning på HauHau — nästa konkreta steg

55. **Trimma journal-injektionen**: journalcontext ska ha egen tokenbudget med
    LRU-urval, aldrig "så mycket som ryms".
56. **Skill-indexet är betalt varje tur**: håll det under ~600 tokens totalt
    (4–6 skills à 100); ett växande skillbibliotek kräver bättre routing, inte
    längre index.
57. **Bygg token-mätning in i /perf**: per slot (system, skills, minne, historik,
    senaste verktygsresultat) — du kan inte styra det du inte ser.
58. **A/B-testa TOON eller tabellformat för brain-context**: sannolikt 30–50 %
    färre tokens för samma fakta; verifiera med /eval att återkallelsen står sig.
59. **Sätt max_tokens per uppgiftstyp**: lookup 100, sammanfattning 400,
    kodskrivning 2000 — en config-tabell i stället för en global siffra.
60. **Gör tokensnålhet till en eval-dimension**: rapportera "tokens per lyckad
    uppgift" bredvid träffsäkerhet i /eval, så förblir effektiviseringar
    synliga i varje förändring.

---

### Källor (huvudsakliga)

- [Anthropic: Effective Context Engineering](https://www.anthropic.com/research/effective-context-engineering-for-ai-agents)
- [Firecrawl: Token Optimization — 9 techniques](https://www.firecrawl.dev/blog/llm-token-optimization), [DataHub: Context Window Optimization](https://datahub.com/blog/context-window-optimization)
- [Zylos: Prompt Caching for AI Agents](https://zylos.ai/research/2026-02-24-prompt-caching-ai-agents-architecture)
- [TOON-formatet + benchmark](https://github.com/toon-format/toon), [JSON/YAML/XML/TOON-jämförelse](https://medium.com/@michael.hannecke/beyond-json-picking-the-right-format-for-llm-pipelines-b65f15f77f7d)
- [LLMLingua-genomgång](https://www.prompthub.us/blog/compressing-prompts-with-llmlingua-reduce-costs-retain-performance)
- [AWS: Token Efficiency Playbook (RocketKV)](https://builder.aws.com/content/3FRlppwY0rQsApCRxEksJP0s6hX/the-token-efficiency-playbook-10-methods-to-spend-less-on-llm-inference)
- [Spheron: KV Cache & Long-Context Economics](https://www.spheron.network/blog/context-engineering-production-ai-agents-kv-cache-long-context)
- [tiktoken](https://github.com/openai/tiktoken), [IBM: Token Optimization](https://developer.ibm.com/articles/awb-token-optimization-backbone-of-effective-prompt-engineering)
