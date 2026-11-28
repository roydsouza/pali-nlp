"""B3 reference fixtures: DPD-derived split/lemma fixtures for MN 10, MN 118, SN 56.11.

Reads the Tipitaka mūla files with pali_nlp.scripts.study's own segment reader and
tokenizer (imported read-only), then records for every unique token the exact DPD
row: release, lookup key, headword IDs, full grammar JSON, full deconstructor split
list. Raw and DPD-derived only — the scoring job (pilot) consumes these; per design
rev 4 they are regression fixtures, not independent gold.

Usage: python3 pali_fixtures.py <out_dir>
"""
import json
import sqlite3
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from pali_nlp.scripts.study import (  # noqa: E402
    WORD,
    display_id,
    find_mula,
    normalize,
    read_segments,
    sutta_key,
)

VAULT = Path.home() / "Library" / "Mobile Documents" / "iCloud~md~obsidian" / "Documents" / "Tipitaka"
DPD = Path.home() / ".local" / "share" / "pali-nlp" / "dpd" / "current" / "dpd.db"
SUTTAS = ["MN 10", "MN 118", "SN 56.11"]


def main(out_dir: Path) -> int:
    out_dir.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(f"file:{DPD}?mode=ro", uri=True)
    release = db.execute(
        "select value from db_info where key='dpd_release_version'"
    ).fetchone()[0]

    import hashlib

    import subprocess

    helper_commit = subprocess.run(
        ["git", "-C", str(Path.home() / "pali-nlp"), "rev-parse", "study-v0"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    # Tipitaka vault revision: the generator does not read the vault's git
    # metadata; the revision is recorded from the independent provenance check
    # of 2026-11-27.
    tipitaka_revision = "99e1a0d5b911c46d6d29c76d56700602e1c6a12d"

    def sha256(path: Path) -> str:
        h = hashlib.sha256()
        h.update(path.read_bytes())
        return h.hexdigest()

    manifest = {
        "type": "pali-nlp reference fixtures (DPD-derived, not independent gold)",
        "generated": date.today().isoformat(),
        "generated_by": "tests/gold/pali_fixtures.py, from design rev 4 provenance rules",
        "dpd_release": release,
        "dpd_path": "~/" + str(DPD.relative_to(Path.home())),
        "helper_commit": helper_commit,
        "tipitaka_revision": tipitaka_revision,
        "tipitaka_revision_source": "recorded from the independent provenance check "
        "(2026-11-27); the generator does not read the vault's git metadata",
        "source": "Tipitaka vault mūla files, read with pali_nlp study-v0 helpers",
        "mula_hashes": {},
        "suttas": [],
        "totals": {},
    }

    for sid in SUTTAS:
        key = sutta_key(sid)
        mula, only = find_mula(VAULT, key)
        tokens: dict[str, dict] = {}
        n_lines = n_tokens = 0
        for section, pali, english in read_segments(mula, only):
            n_lines += 1
            for w in WORD.findall(pali):
                n_tokens += 1
                n = normalize(w)
                rec = tokens.get(n)
                if rec is not None:
                    rec["occurrences"] += 1
                    continue
                row = db.execute(
                    "select headwords, grammar, deconstructor from lookup where lookup_key=?",
                    (n,),
                ).fetchone()
                hw = json.loads(row[0]) if row and row[0] else []
                gr = json.loads(row[1]) if row and row[1] else []
                de = json.loads(row[2]) if row and row[2] else []
                if hw:
                    status = "headword-hit"
                elif de:
                    status = "split-candidates"
                elif row:
                    status = "lookup-no-content"
                else:
                    status = "miss"
                tokens[n] = {
                    "form": w,
                    "lookup_key": n,
                    "status": status,
                    "headword_ids": hw,
                    "grammar": gr,
                    "splits": de,
                    "occurrences": 1,
                    "first_seen": {
                        "sutta": display_id(key),
                        "file": mula.name,
                        "section": section,
                        "pali_line": pali,
                    },
                }
        counts: dict[str, int] = {}
        for rec in tokens.values():
            counts[rec["status"]] = counts.get(rec["status"], 0) + 1
        payload = {
            "sutta": display_id(key),
            "mula_file": mula.name,
            "section_filter": only,
            "dpd_release": release,
            "provenance": "DPD-derived; each token stores the exact lookup-table row "
            "(headword IDs, grammar JSON, deconstructor splits) at the release above. "
            f"Mūla read at Tipitaka revision {tipitaka_revision} (recorded from the "
            "independent provenance check), helpers at "
            f"{helper_commit}.",
            "lines": n_lines,
            "tokens_total": n_tokens,
            "tokens_unique": len(tokens),
            "status_counts": counts,
            "tokens": sorted(tokens.values(), key=lambda r: r["lookup_key"]),
        }
        dest = out_dir / f"{key}.fixtures.json"
        dest.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
        manifest["suttas"].append(display_id(key))
        manifest["mula_hashes"][mula.name] = sha256(mula)
        manifest["totals"][display_id(key)] = {
            "lines": n_lines,
            "tokens": n_tokens,
            "unique": len(tokens),
            **counts,
        }
        print(f"{display_id(key)}: {n_lines} lines, {n_tokens} tokens, "
              f"{len(tokens)} unique -> {dest.name} {counts}")

    (out_dir / "MANIFEST.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print(f"manifest -> {(out_dir / 'MANIFEST.json').name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1])))
