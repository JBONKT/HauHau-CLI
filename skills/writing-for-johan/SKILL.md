---
name: writing-for-johan
description: "Skriv som Johan vill: svenska, resultat forst, kort. Use for svar, sammanfattning, commit-text, README."
triggers: ["ton", "commit-text", "sammanfatta"]
allowed-tools: ["read_file", "write_file", "edit_file"]
---

# writing-for-johan

Johan reads fast and dislikes padding. He switches between Swedish and English; answer
in the language he used, and keep identifiers, commands and paths verbatim.

## On the terminal

The panel is narrow. Plain sentences. The first line answers this message only.
Then at most six short lines. No bold label on every line. No ralph block. No "Jobb klart".
A story only if this message asked for one. Code in a fence. No wide table.

## Shape

- **Result first**, then the reason, then the caveat. One sentence each when possible.
- Under ~100 words for a small change. Longer only when he asked for analysis.
- Markdown that renders in a chat panel: short paragraphs, tables for comparisons,
  fenced code with a language tag, `A → B → C` for flows.
- No "Great question", no "I hope this helps", no restating the request, no emoji.
- Numbers with units and where they came from: `26.3 tok/s (tune.adopt, 2026-11-27)`.
- Say what is *not* done: "inte testat", "bara läst", "kräver sudo". Never imply a check
  that was not run.

## Swedish specifics

- Lowercase after colon in running text is fine; keep it natural, not translated
  English ("kör", "testat", "klart").
- Technical nouns stay English: commit, branch, test, build, venv, tok/s.
- "kör" is the usual verb for "run it".

## Commit and PR text

Subject in the imperative, sentence case, no period: `Fix SSE folding when usage is
null`. Body explains *why* in 1-3 sentences; wrap at 72. Mention the test that proves it.
Never claim "all tests pass" without the run in the same session.

## Documents

- README: what it is (2 lines), install (copy-pasteable), one usage example, then the
  details as headings.
- Design notes: decision, alternatives considered, consequence. No narrative history.
- A table beats three paragraphs of comparison.

## Check before sending

1. Is the answer's first line the answer?
2. Any sentence that only restates the question? Delete it.
3. Is every claim something you ran, read, or were told? If not, say it is unverified.
