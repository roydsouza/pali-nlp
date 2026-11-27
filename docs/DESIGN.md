# pali-nlp design

The vault is the product; this repo is the tooling. One deterministic pipeline, one
local database, three surfaces the reader already uses. No new application, no bulk
data in any repository.

Plan and status live in the project vault; `TASKS.md` in this repo is the work contract.

## 1 · Purpose

Help the reader read Pāli — split, parse, gloss, cross-reference every word — then
support translating texts with no English translation. Learning surfaces first;
commentary tools (canon+commentary concordance, commentary aligner) serve translation
later.

## 2 · Sources — pinned by version

| Source | Version | Location | Licence |
|---|---|---|---|
| SuttaCentral bilara-data (`root/pli/ms`, `translation/en/sujato`, `translation/en/brahmali`; sparse, branch `published`) | rev `1916f653` (2026-11-27) | `~/.local/share/pali-nlp/bilara/src` (pin record `PIN.md` beside it) | repo CC0 (translations CC0 by SuttaCentral rule); Pāli public domain; credit Sujato and SuttaCentral on every generated page and dataset |
| Digital Pāḷi Dictionary (`dpd.db`) | 2026-10-26 (89,763 headwords; 852,425 split forms) | `~/.local/share/pali-nlp/dpd/current/dpd.db` | CC BY-NC-SA 4.0 — published DPD-derived artifacts carry Bodhirasa attribution, the DPD release used, and the licence terms |
| CSCD (VRI edition, XML mirror) | rev `f588771` (2026-11-27) | `~/.local/share/pali-nlp/cscd/src` | **not public domain** — non-commercial use with VRI attribution; local only, never bulk-published; written permission pending before anything wider |
| Known Words | live list | Tipitaka vault `study/Known Words.md` | the reader's own list |
| Reference set | **DPD-derived regression fixtures** (labeled: DPD release, lookup key/headword ID, split provenance) + expert-annotated items where found; provenance-checked | re-checked at each release | `tests/gold/` |

Nothing bulk is committed: sources pinned outside iCloud, database built, repo holds
code, docs and small fixtures only.

### Use or build

No off-the-shelf product does what this project needs; nothing that exists is rebuilt.

- Dictionary, lemmata, splits — use DPD (pinned); build only the over-split filter.
- Aligned Pāli↔English — use bilara-data (pinned); build the concordance over it.
- BuddhaNexus segmented-pali: a machine word-segmented corpus including commentaries —
  a scorer reference for the sandhi pilot **only after** its corpus licence and
  attribution are verified, and even then never gold.
- Prior art, not rebuilt: Simsapa's agent CLI (Apache-2.0; a different surface) and
  DharmaNexus's matchers (their data inputs, never their code).
- Academic sandhi work (ISCLS 2019; CVMI 2026 review): cited; DPD's Deconstructor
  stays the splitter of record.

## 3 · Data — `pali.db`

SQLite at `~/.local/share/pali-nlp/db/pali.db`, built by `pali-build` from the pinned
sources. A cache, never committed, rebuildable at any time.

Tables: `segments` (ID, sutta, tree, language, text), `tokens` (normalized forms in
order), `analyses` (form → lemmas, grammar, meaning), `splits` (form → parts,
provenance `dpd|rule`), `concordance` (headword → segments, canon and commentaries),
`frequency`, `known_words` (snapshot; master list stays in the vault), `alignment`
(commentary lemma ↔ root segment; later).

A build manifest records source versions, row counts, build time. Sujato's English is
stored per segment with the licence note carried to every generated page.

## 4 · Engine — the `pali_nlp` package

Extends the existing package (ingester, DPD lemmatizer, frequency, graded reader,
vocabulary writer, SRS cards) with `pali-study` (interlinear study pages) and the DPD
expansion module (`lemmas`, `from_ascii`, `en_to_pali`, `pali_to_en`, `frequency(lemma)`).

Pipeline: normalize → tokenize → split → parse → gloss → concordance, grading, SRS.

- **Normalize** — lower-case, ṁ→ṃ, apostrophes dropped, **Unicode NFC before the
  tokenizer** (decomposed a+macron ≡ ā; in the code since `2bb3949`, merged to
  `main` `8924beb` — the contract test stays).
- **Tokenize** — contract: one script run per token; letters only, no digits; an
  apostrophe may appear once inside a token (*sabb'eva*); a second apostrophe starts
  a new token.
- **Split** — DPD deconstructor first:
  1. ask DPD for **all** splits, not just the first;
  2. keep a candidate **only when every part resolves on its own** (DPD lookup-table
     entry or headword); a split with an unresolved part is discarded, never printed
     (in the code since `2bb3949`);
  3. a small closed rule set filters the survivors for over-splitting;
  4. no survivor → the token is *unresolved*: print "not in DPD" and nothing more;
  5. among survivors DPD's own order ranks first; the scored ranker is adopted only
     if it beats the "first fully-resolving DPD split" baseline on the reference set;
  6. custom rules only where the reference-set evaluation shows a gap, each with a
     test.
- **Parse** — form → candidate lemmas with grammar. The scored, context-aware choice
  acts only when confident — a stated threshold: a score margin over the next-best
  candidate, tuned on the reference set and recorded with the pilot's numbers. Below
  it the candidates are listed (≤3, DPD's order), nothing silently chosen. The
  context-free `ebt_count` rule is a tie-break among already-listed candidates, never
  a default.
- **Gloss** — lemma → short meaning, DPD entry as citation.

Remaining v0 limits (stated on generated pages): headword chosen without context; no
context grammar reading. Two of the original four (missing NFC; printing a split with
an unresolved part) died at merge (`2bb3949` → `main` `8924beb`) — the contract tests
keep them dead. The scored ranker and the demoted tie-break target the remaining two.

Retired: Stage 1C `pali-write` (vocab callouts into mūla files). Study pages replace
it; mūla files are read-only to the pipeline.

## 5 · Surfaces

1. **`pali` CLI** — every answer cites its sources (segment ID + DPD entry), never
   model memory: `study <sutta>` (the ID is pinned:
   `^[a-z]{2,5}\d{1,4}(\.\d{1,4}){0,2}$`; the generated filename derives from the
   validated ID alone), `gloss <form>`, `occur <word>`, `quiz <sutta>`, and
   `known add <word>` (validated: must resolve to a DPD headword directly or through
   its inflections; refused with the reason, never appended raw).
   **Miss contract:** an unresolved lookup prints `not found` with the query echoed
   and nothing else; the tutor may paraphrase only what the CLI printed.
2. **Study pages** — `Tipitaka/study/<ID> Study.md`, generated, marked do-not-edit,
   regenerable; `Study Index.md` lists them.
3. **Tutor** — a conversational tutor grounded on CLI output (deterministic lookups
   are token-free; the model reads and explains). Local-MLX tutor deferred.
4. **Flashcards** — existing `pali-srs`; cards from words actually met and not yet
   known, ordered by canon frequency.
5. **Concordance & commentary tools** (Phase 3) — concordance over canon and
   commentaries; commentary aligner: exact quotation match first, then
   frequency-assisted alignment, scored on checked samples.

## 6 · Ratchet

- Reference set, honestly labeled: DPD's own analyses are **regression fixtures, not
  independent gold** — each stored DPD-derived with its release, lookup key/headword
  ID and exact split provenance. Expert-annotated material, when found, is the
  independent gold; provenance is checked before anything enters the set. The reader
  judges usefulness.
- BuddhaNexus segmented-pali is **held out of scored ratchets** until its corpus
  licence and attribution are verified; then it joins as a machine-produced scorer
  reference, never gold.
- Regression suite before every engine change; a fixture regression does not merge.
- Blind judging wherever a model is involved in scoring.
- New source releases: download, verify, rebuild, adopt only if the ratchet holds.

## 7 · Write paths — exact, for sandbox enforcement

| Path | Writer | Contents |
|---|---|---|
| `Tipitaka/study/*.md`, `Study Index.md` | pipeline | generated pages |
| `Tipitaka/study/Known Words.md` | an assistant at the reader's word | append-only |
| `Tipitaka/Inbox.md` | the vault's caretaker | intake |
| anything else in Tipitaka | — | forbidden (mūla/meta/tutorial/paths read-only) |
| project vault | the caretaker | project pages |
| `~/pali-nlp` | the project team, by review | code, docs, tests; no data, no databases (small fixtures only) |
| `~/.local/share/pali-nlp/` | pipeline + maintainer | pinned sources, build cache, `db/pali.db`, `logs/` |
| `~/.local/share/pali-nlp/` scratch | pipeline | temporary/atomic outputs (`.tmp`, `.part`), caches, logs — inside this root only |

Writes outside these paths are a defect: report, don't extend. **Symlink traversal is
rejected at every write path**; **the pinned source trees are read-only to the
pipeline** — writes land in build outputs and scratch, never in `bilara/`, `cscd/`,
`dpd/`.

## 8 · Keeping current

Monthly checks for DPD, bilara, CSCD (the DPD updater already runs by launchd on the
28th). Verify checksum and tag, rebuild, adopt only if the ratchet holds; else keep
aside and report. The maintainer owns the check; the engine never re-pins a source.

## 9 · Licences — local vs public, per source

- Pāli root texts: public domain.
- bilara-data: repo CC0; Sujato's English additionally under his explicit permission —
  the Sujato + SuttaCentral credit stays on every generated page and dataset, in any
  release.
- CSCD (VRI): **not public domain** — local, non-commercial use with VRI attribution;
  no bulk CSCD publication; one-line quotes on generated pages are a **cautious
  project limit, not a licence grant**; written permission pending before anything
  wider.
- DPD: CC BY-NC-SA 4.0 — local use fine; published DPD-derived artifacts carry
  Bodhirasa attribution, the DPD release used, and the same licence terms.
- Any public release of the repo ships the credits above; bulk data stays
  uncommitted, and CSCD-derived bulk data is never public.

`pali.db` is not committed and not released: rebuilt from the pinned sources, and a
released copy would carry CSCD-derived text under VRI's non-commercial terms.
