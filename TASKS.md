# TASKS.md — draft for `~/pali-nlp/TASKS.md`

*Drafted by Nemesis 2026-11-27 from the Pali NLP vault's `Status.md` (2026-11-27 state)
and `Plan.md`. To be carried into the repo by Galena. When carried, delete this draft.*

# pali-nlp — the work contract

Phases with checklists. A box is ticked only when the work is **verified**; evidence
lives in the Pali NLP vault's `Progress Log.md`. Owners: see the vault's `Plan.md`.

## Phase 0 · Set up — done

- [x] Proposal reviewed (Galena, Lilith, Minerva, Serenity); approved by Roy with revisions (2026-10-29)
- [x] Revision brief to Nemesis (2026-10-29); design drafted in the vault and committed (`e7a1783`, 2026-11-27), under review (Lilith, Minerva)
- [x] Pali NLP vault created, dashboard, banner and Directory card (2026-10-29)
- [x] Clearance ratified: Nemesis caretaker of the vault, full read/write in Tipitaka (2026-10-29)
- [x] Vault registered in `vaults.json` (2026-11-27)
- [x] DPD 2026-10-26 pinned at `~/.local/share/pali-nlp/dpd/current` (89,763 headwords, 852,425 split forms); monthly updater on launchd (28th 03:15)
- [x] bilara-data pinned: rev `1916f653`, sparse `root/pli/ms` + `translation/en/{sujato,brahmali}`, 12,001 files, pin record `PIN.md` (2026-11-27)
- [x] CSCD pinned: rev `f588771`, `~/.local/share/pali-nlp/cscd/src` (2026-11-27)
- [ ] Repository README and developer docs (Serenity; design draft ready at Nemesis's desk `drafts/pali-nlp-repo-docs/`)
- [ ] Athena's survey of existing Pāli tools folded into the design
- [ ] README stale-path fix: the tutorial link and `PALI_VAULT` example still point at `~/pali_canon`; the vault is `Tipitaka` (remote `pali-canon`) — fix with the docs commit

## Phase 1 · Sandhi pilot — not started

- [ ] Gold passages assembled for MN 10, MN 118, SN 56.11 (DPD's own analyses first; source-checked by Minerva)
- [ ] DPD splitter wrapped, with the over-splitting filter
- [ ] Splitter scored against the gold; results recorded in the vault's Progress Log
- [ ] Lilith's attack pass on the parser
- [ ] Scored, context-aware headword choice replaces the context-free rule (fallback kept)

## Phase 2 · Study pages and tutor — v0 working

- [x] v0 study pages: `pali-study <sutta>` writes `Tipitaka/study/<ID> Study.md` (DPD grammar and meanings, DPD splits, Sujato's English, known words skipped). MN 10, MN 118, SN 56.11 generated. 5 tests; branch `study-v0` (Galena, 2026-10-29)
- [x] Known-words list (`Tipitaka/study/Known Words.md`)
- [ ] `study-v0` reviewed (Minerva, Lilith — a Lilith block was found and fixed on `dpd-expand` `6bcc25e`, 2026-11-27) and merged by Galena
- [ ] Nemesis reviews the v0 code and takes ownership (repo write access pending Roy's decision)
- [ ] Standing rule live: "study <sutta>" → `pali-study`, link the page, tutor from it
- [ ] `pali.db` built from the pinned sources (`pali-build`)
- [ ] The `pali` CLI for tutoring with citations: `gloss`, `occur`, `quiz`, `known add` (§5 of DESIGN.md)
- [ ] Flashcards from words Roy meets that are not in Known Words (extends `pali-srs`)
- [ ] Roy reads the three pilot suttas and judges whether it helps (MN 118 in progress, 2026-11-27)

## Phase 3 · Across the canon

- [ ] Concordance over the whole canon *and* commentaries (bilara + CSCD)
- [ ] Parallel-passage finder; commentary aligner (commentary lemma ↔ root segment)
- [ ] Study pages for any sutta, on request
- [ ] Optional: Obsidian hover/click plugin
- [ ] CSCD imports into Tipitaka (DN+MN commentaries first) — Galena imports, Samira audits after each, Tipitaka hub counts updated

## Standing

- Monthly source check (DPD, bilara, CSCD): verify, rebuild, adopt only if the ratchet holds — Galena
- Regression suite before every engine change; gold regressions block merge
- Pointers: the Tipitaka vault's `meta/TASKS.md` Phase 17 points here rather than duplicating (verify the pointer when carried in)
