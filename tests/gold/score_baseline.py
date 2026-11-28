"""B3 scoring half: baseline + contract rules over the reference fixtures (read-only).

For every split-bearing fixture record (DPD release 2026-10-26):
  - resolve each part of each of DPD's splits (normalize -> lookup table or headword);
  - baseline = study-v0's printed behaviour (first deconstructor split, printed even
    when a part is unresolved);
  - contract = design rev 4 §4: keep the first split whose parts ALL resolve, else
    the token is unresolved;
  - normalize variant test: for missed tokens, retry with final n->ṃ (pre-ti class).

Read-only: opens dpd.db mode=ro and reads the desk fixtures. Writes scores only.
"""
import json
import sqlite3
import sys
from collections import Counter
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
DPD = Path.home() / ".local" / "share" / "pali-nlp" / "dpd" / "current" / "dpd.db"
SUTTAS = ["mn10", "mn118", "sn56.11"]


def normalize(word: str) -> str:
    return word.lower().replace("ṁ", "ṃ").replace("’", "").replace("'", "")


def main() -> int:
    db = sqlite3.connect(f"file:{DPD}?mode=ro", uri=True)
    release = db.execute("select value from db_info where key='dpd_release_version'").fetchone()[0]

    def row(key: str):
        return db.execute(
            "select headwords, grammar, deconstructor from lookup where lookup_key=?", (key,)
        ).fetchone()

    def resolves(part: str) -> bool:
        p = normalize(part)
        r = row(p)
        if not r:
            return False
        hw = json.loads(r[0]) if r[0] else []
        return bool(hw)

    report = {"type": "pali-nlp B3 scoring (baseline vs contract, DPD release " + release + ")",
              "generated": date.today().isoformat(), "suttas": {}}
    for name in SUTTAS:
        data = json.loads((HERE / f"{name}.fixtures.json").read_text(encoding="utf-8"))
        sutta = data["sutta"]
        stats = Counter()
        details = []
        for t in data["tokens"]:
            splits = t["splits"]
            if not splits:
                continue
            stats["records_with_splits"] += 1
            parsed = [[p.strip() for p in s.split("+")] for s in splits]
            first = parsed[0]
            first_ok = all(resolves(p) for p in first)
            any_ok = next((s for s in parsed if all(resolves(p) for p in s)), None)
            # study-v0 baseline prints the first split regardless
            if not first_ok:
                stats["baseline_prints_partial"] += 1
            # contract keeps the first fully-resolving split, else unresolved
            if first_ok:
                stats["contract_keeps_first"] += 1
            elif any_ok:
                stats["contract_promotes_later_split"] += 1
                details.append({"form": t["form"], "first": splits[0],
                                "promoted": splits[parsed.index(any_ok)]})
            else:
                stats["contract_marks_unresolved"] += 1
                details.append({"form": t["form"], "all_splits": splits})
            if len(parsed) > 1:
                stats["records_with_multiple_splits"] += 1
        report["suttas"][sutta] = {"counts": dict(stats), "details": details}
        print(sutta, dict(stats))

    # normalize variant test for the four misses
    variants = []
    for name in SUTTAS:
        data = json.loads((HERE / f"{name}.fixtures.json").read_text(encoding="utf-8"))
        for t in data["tokens"]:
            if t["status"] != "miss":
                continue
            k = t["lookup_key"]
            if k.endswith("n"):
                cand = k[:-1] + "ṃ"
                hit = bool(row(cand) and (json.loads(row(cand)[0]) if row(cand)[0] else []))
                variants.append({"sutta": data["sutta"], "form": t["form"],
                                 "variant": cand, "resolves": hit})
            else:
                variants.append({"sutta": data["sutta"], "form": t["form"],
                                 "variant": None, "resolves": False})
    report["miss_variants_n_to_mm"] = variants
    for v in variants:
        print("miss", v["form"], "->", v["variant"], "resolves:", v["resolves"])

    (HERE / "SCORES.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print("-> SCORES.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
