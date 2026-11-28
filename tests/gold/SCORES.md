# Baseline vs contract on the reference fixtures

Run of `score_baseline.py` over the fixtures in this directory (DPD release
v0.4.20261026, read-only: `dpd.db` mode=ro + the fixture files). Full numbers in
`SCORES.json`.

## Headline

- **126 split-bearing records** (MN 10: 61, MN 118: 27, SN 56.11: 38).
- **The contract keeps DPD's first split in all 126** — the first split's parts all
  resolve at headword level in every case, so the rev-4 guard ("keep only
  fully-resolving candidates") changes nothing on the pilot suttas. That is the
  expected result after `2bb3949`: the guard is defensive, and these are exactly the
  three suttas the fix was tested against. The contract test still belongs in the
  suite — it protects the corpus, not these three suttas.
- **23 records carry multiple candidate splits** (MN 10: 10, MN 118: 7, SN 56.11: 6)
  — the scored ranker's real material (e.g. `upaṭṭhitāssa`: *upaṭṭhita + assa* /
  *upaṭṭhito + assa* / *upaṭṭhitā + assa* / *upaṭṭhitaṃ + assa*).
- **The final-n/ṃ normalize rule is confirmed by test, not by argument:** with a
  final *n*→*ṃ* retry, `vuttan`→`vuttaṃ`, `lokasmin`→`lokasmiṃ`,
  `nirodhadhamman`→`nirodhadhammaṃ` all resolve against the same DPD release;
  `āgamessāmī` has **no exact lookup row at DPD v0.4.20261026** (no n-ending, no
  variant — recorded as such).

## Per-sutta counts (also in `SCORES.json`)

| Sutta | records with splits | first split fully resolves | >1 candidate |
|---|---|---|---|
| MN 10 | 61 | 61 | 10 |
| MN 118 | 27 | 27 | 7 |
| SN 56.11 | 38 | 38 | 6 |

## What this means for Phase 1

1. **Baseline to beat is clean:** on the pilot corpus the "first fully-resolving
   DPD split" baseline never has to fall through to unresolved — the ranker's job
   is *choosing among* the 23 multi-candidate records, plus the filter rules, not
   repairing partial splits.
2. **The normalize rule is now a tested rule, not a hypothesis:** one rule (final
   n→ṃ before lookup) resolves three of the four misses; the fourth is a DPD-gap
   candidate (custom rule with test, or upstream report to DPD). **Caveat:** the
   retry as run here fires only for tokens *already marked miss* and only when the
   key ends in *n* — it is **not** a corpus-wide normalize rule. If promoted, its
   blast radius (final-*n* words that are not pre-*ti* sandhi, e.g. *brahman*) is
   unmeasured by these fixtures; design rev 4.1 scopes it as a miss-only fallback
   with provenance flagging and a blast-radius gate (§4 item 7).
3. **What the pilot still owes:** the ranker + filter scored against the 23
   multi-candidate records, expert-annotated gold where found, and the
   blind-judging step if a model enters scoring.
