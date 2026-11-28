# pali-nlp — TASKS

The work contract: phases with checklists. A box is ticked only when the work is
verified, with evidence linked from the project vault's Progress Log.

## Phase 0 · Set up — done except docs

- [x] Proposal reviewed and approved with revisions by the owner (2026-10-29)
- [x] Design drafted, reviewed (parser pass: PASS; sources/licences pass: PASS; rev 4 carries both reviewers' alignments), 2026-11-27
- [x] Project vault created with dashboard, banner and directory card (2026-10-29)
- [x] Caretaker role ratified: the design author maintains the project vault with full read/write in the Tipitaka vault (2026-10-29)
- [x] Vaults registered (2026-11-27)
- [x] DPD 2026-10-26 pinned at `~/.local/share/pali-nlp/dpd/current` (89,763 headwords, 852,425 split forms); monthly updater on launchd (28th 03:15)
- [x] bilara-data pinned: rev `1916f653`, sparse `root/pli/ms` + `translation/en/{sujato,brahmali}`, 12,001 files, pin record `PIN.md` (2026-11-27)
- [x] CSCD pinned: rev `f588771`, `~/.local/share/pali-nlp/cscd/src` (2026-11-27)
- [x] Reference fixtures generated for the three pilot suttas (1,040 unique tokens with exact DPD rows; 126 split-bearing records); provenance check passed (2026-11-27)
- [x] Repository README and developer docs (on branch `docs/design` `dd67118`, merged to `main` `ca3e410`, 2026-11-27)
- [x] Survey of existing Pāli tools folded into the design (2026-11-27)

## Phase 1 · Sandhi pilot — fixtures in, scoring next

- [x] Reference fixtures: MN 10 (461 unique tokens), MN 118 (339), SN 56.11 (240), DPD-derived with exact provenance (2026-11-27)
- [x] Fixtures, generator and baseline scoring harness in `tests/gold/` (branch `b3-gold`, pending review and merge, 2026-11-27)
- [x] Provenance check of the fixtures passes (2026-11-27)
- [ ] Any expert-annotated gold joins the set
- [ ] DPD splitter wrapped, with the over-splitting filter
- [ ] Splitter scored against the fixtures; results recorded
- [ ] Reviewer attack pass on the parser
- [ ] Scored, context-aware headword choice replaces the context-free rule (fallback demoted to tie-break)

## Phase 2 · Study pages and tutor — v0 merged

- [x] v0 study pages: `pali-study <sutta>` writes `Tipitaka/study/<ID> Study.md` (DPD grammar and meanings, DPD splits, Sujato's English, known words skipped). MN 10, MN 118, SN 56.11 generated (2026-10-29)
- [x] Known-words list (`Tipitaka/study/Known Words.md`)
- [x] v0 reviewed and merged: review fixes `6bcc25e`, `2bb3949`, `e789b14`, `8924beb` on `main`, the three study pages regenerated (2026-11-27)
- [ ] The design author reviews the merged v0 code and takes ownership (write access pending the owner's decision)
- [ ] Standing rule live: "study <sutta>" → `pali-study`, link the page, tutor from it
- [ ] `pali.db` built from the pinned sources (`pali-build`)
- [ ] The `pali` CLI for tutoring with citations: `gloss`, `occur`, `quiz`, `known add` (§5 of DESIGN.md)
- [ ] Flashcards from words the reader meets that are not in Known Words (extends `pali-srs`)
- [ ] The reader judges the three pilot suttas and whether it helps (first verdict pending, 2026-11-27)

## Phase 3 · Across the canon

- [ ] Concordance over the whole canon *and* commentaries (bilara + CSCD)
- [ ] Parallel-passage finder; commentary aligner (commentary lemma ↔ root segment)
- [ ] Study pages for any sutta, on request
- [ ] Optional: Obsidian hover/click plugin
- [ ] CSCD imports into Tipitaka (DN+MN commentaries first), audit pass and counts after each import

## Standing

- Monthly source check (DPD, bilara, CSCD): verify, rebuild, adopt only if the ratchet holds — the maintainer
- Regression suite before every engine change; fixture regressions block merge
- Pointers: the Tipitaka vault's `meta/TASKS.md` Phase 17 points here rather than duplicating (verify the pointer when this file lands)
