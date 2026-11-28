# Reference fixtures — MN 10, MN 118, SN 56.11

DPD-derived regression fixtures for the Phase 1 sandhi pilot (design §6). They
record what the pinned DPD says; they cannot validate DPD itself, and they are
**not independent gold**. Expert-annotated material, when found, joins as the
independent gold.

Regenerate with:

```
python3 tests/gold/pali_fixtures.py tests/gold
```

## Files

| File | What |
|---|---|
| `mn10.fixtures.json`, `mn118.fixtures.json`, `sn56.11.fixtures.json` | one record per unique token: `form`, normalized `lookup_key`, `status`, `headword_ids`, full `grammar` JSON, full `splits` (deconstructor list), `occurrences`, `first_seen` (file, section, Pāli line) |
| `MANIFEST.json` | generation date, DPD release, helper commit, Tipitaka revision, per-sutta totals, mūla file hashes |
| `pali_fixtures.py` | the generator: reads the vault mūla files with `pali_nlp.scripts.study`'s own segment reader and tokenizer, records the exact DPD lookup-table row per token (nothing truncated, filtered or chosen) |
| `score_baseline.py` | the scoring harness: DPD's first-split baseline vs the design §4 split contract over every split-bearing record, plus the miss-retry variant test; writes `SCORES.json` |
| `SCORES.json`, `SCORES.md` | the recorded baseline run and its interpretation |

## Provenance chain

**Licence:** the fixtures carry **no CSCD/VRI text**. The Pāli lines come from the
mūla layer, whose source is SuttaCentral/Bilara (CC0) + Bhikkhu Sujato; the
commentary layer (which the fixtures do not touch) is the CSCD one. The full
licence notice — DPD release, licence URIs and the script/manifest split — is in
[`LICENSE`](LICENSE) in this directory. Short form: *Pāli texts via
SuttaCentral/Bilara, CC0; fixture data is DPD-derived (Digital Pāḷi Dictionary by
Bodhirasa, CC BY-NC-SA 4.0); not independent gold.*

- Tipitaka vault mūla files (`mula/sutta/…`, `sn56.md` holds SN 56.11) → tokenized
  with the study code's `WORD` regex and `normalize`.
- Each unique token's **exact** DPD lookup row at release **v0.4.20261026**:
  headword IDs, full grammar JSON, full deconstructor split list. The fixtures carry
  the raw row, so any scorer can be replayed against it.
- `MANIFEST.json` records the helper commit, the Tipitaka revision (from the
  independent provenance check of 2026-11-27 — the generator does not read the
  vault's git metadata) and SHA-256 hashes of the three mūla files.

## Counts

| Sutta | Lines | Tokens | Unique | headword-hit | split-candidates | miss |
|---|---|---|---|---|---|---|
| MN 10 | 177 | 2,256 | 461 | 457 | 3 | 1 |
| MN 118 | 143 | 1,480 | 339 | 333 | 5 | 1 |
| SN 56.11 | 55 | 597 | 240 | 238 | 0 | 2 |

457+333+238 = **1,028 of 1,040 unique tokens resolve directly** in DPD's lookup
table; only 8 fall through to deconstructor-only candidates, 4 miss entirely.
**Split material is bigger than the 8:** 118 of the direct hits *also* carry
deconstructor splits in their lookup row (mostly pre-*ti* enclitics,
`abhinanduṃ + iti`-class) — so the fixtures hold exact split data for **126
records** in total, stored unfiltered.

## The four misses — verified at source, and what they teach

| Form | Sutta | The vault's own text | Class |
|---|---|---|---|
| `lokasmin` | SN 56.11 | `…kenaci vā lokasmin"ti` | observed final-n before *ti*; candidate ṃ→n normalization (origin not separately verified from this provenance chain) |
| `nirodhadhamman` | SN 56.11 | `…sabbaṁ taṁ nirodhadhamman"ti` | same class |
| `vuttan` | MN 10 | `idametaṁ paṭicca vuttan"ti` | same class |
| `āgamessāmī` | MN 118 | `…komudiṁ cātumāsiniṁ āgamessāmī"ti` | **no exact lookup row at DPD v0.4.20261026** (precise statement; what it implies beyond that is separate work) |

So the first Phase-1 datapoint is already here: a **candidate final-n/ṃ
normalization retry** (design §4 item 7: miss-only, provenance-flagged) resolves
three of the four misses with no dictionary change; the fourth has no exact lookup
row at this release — candidate for DPD's own next release or a recorded custom
rule with a test, per design §4 item 6.

See `SCORES.md` for the baseline vs contract results.
