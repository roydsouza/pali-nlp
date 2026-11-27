"""
pali-study — generate an interlinear study page for one sutta.

    pali-study MN118            # writes <vault>/study/MN 118 Study.md
    pali-study "SN 56.11" --stdout

For each Pāli line of the sutta's mūla file (bold Pāli followed by Sujato's italic
English), every word is looked up in the Digital Pāḷi Dictionary (DPD):

  * inflected form → grammatical analyses (DPD `lookup.grammar`)
  * headword → part of speech and meaning (DPD `dpd_headwords`)
  * unknown as a whole → DPD's sandhi/compound deconstructor, and each part looked up

Words listed in <vault>/study/Known Words.md are left unannotated, so the
scaffolding thins as vocabulary grows. Output is deterministic: the same sutta,
DPD release and known-words list give the same page.

v0 (Galena, 2026-10-29): Phase 2 pulled forward at Roy's request. The sandhi pilot
(Phase 1) will replace the first-split-wins rule below with a scored splitter.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

VERSION = "study-v0"

DEFAULT_VAULT = (
    Path.home() / "Library" / "Mobile Documents" / "iCloud~md~obsidian" / "Documents" / "Tipitaka"
)
DEFAULT_DPD = Path.home() / ".local" / "share" / "pali-nlp" / "dpd" / "current" / "dpd.db"

PALI_LINE = re.compile(r"^\*\*(.+?)\*\*\s*$")
ENGLISH_LINE = re.compile(r"^\*(.+?)\*\s*$")
SECTION = re.compile(r"^##\s+(.+)$")
WORD = re.compile(r"[^\W\d_]+(?:[’'][^\W\d_]+)?")


def nfc(text: str) -> str:
    """Composed Unicode, so a decomposed ā (a + U+0304) is one letter to the tokenizer."""
    return unicodedata.normalize("NFC", text)


def normalize(word: str) -> str:
    """Vault spelling → DPD spelling: NFC, lower case, ṁ → ṃ, apostrophes dropped."""
    return nfc(word).lower().replace("ṁ", "ṃ").replace("’", "").replace("'", "")


SUTTA_KEY = re.compile(r"[a-z]{2,5}\d{1,4}(?:\.\d{1,4}){0,2}")


def sutta_key(arg: str) -> str:
    """'MN 118' / 'mn118' / 'SN 56.11' → 'mn118' / 'sn56.11' (mūla file stem).

    Anything else is refused: the key becomes a file name, so it must never carry
    a path separator, '..' or a glob character.
    """
    key = re.sub(r"\s+", "", arg).lower()
    if not SUTTA_KEY.fullmatch(key):
        sys.exit(f"pali-study: not a sutta id: {arg!r} (e.g. MN118, SN56.11)")
    return key


def display_id(key: str) -> str:
    m = re.match(r"([a-z]+)(.*)", key)
    return f"{m.group(1).upper()} {m.group(2)}" if m else key


@dataclass
class Gloss:
    word: str
    lemma: str = ""
    grammar: str = ""
    meaning: str = ""
    split: str = ""
    found: bool = False
    parts: list[Gloss] = field(default_factory=list)


class DPD:
    def __init__(self, path: Path):
        if not path.exists():
            sys.exit(f"pali-study: DPD database not found at {path} (set PALI_DPD)")
        self.db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        self.cache: dict[str, Gloss] = {}
        self.release = self._release()

    def _release(self) -> str:
        try:
            row = self.db.execute(
                "select value from db_info where key='dpd_release_version'"
            ).fetchone()
            return row[0] if row else "unknown"
        except sqlite3.Error:
            return "unknown"

    def _headword(self, hid: int) -> tuple[str, str, str, int]:
        row = self.db.execute(
            "select lemma_1, pos, coalesce(nullif(meaning_1,''), meaning_2), ebt_count "
            "from dpd_headwords where id=?",
            (hid,),
        ).fetchone()
        if not row:
            return "", "", "", 0
        lemma = re.sub(r"\s+\d+(\.\d+)?$", "", row[0])  # "suta 1" → "suta"
        return lemma, row[1] or "", (row[2] or "").strip(), row[3] or 0

    def _row(self, key: str):
        return self.db.execute(
            "select headwords, grammar, deconstructor from lookup where lookup_key=?", (key,)
        ).fetchone()

    def gloss(self, word: str, depth: int = 0) -> Gloss:
        key = normalize(word)
        if key in self.cache:
            return self.cache[key]
        g = Gloss(word=word)
        row = self._row(key)
        if row:
            headwords = json.loads(row[0]) if row[0] else []
            grammar = json.loads(row[1]) if row[1] else []
            decon = json.loads(row[2]) if row[2] else []
            if headwords:
                # Prefer the headword most frequent in the early texts (DPD ebt_count), so
                # e.g. "ahaṃ" resolves to the pronoun, not "aha" (day). Context-free: the
                # sandhi pilot (Phase 1) replaces this with a scored choice.
                cands = [self._headword(h) for h in headwords]
                lemma, pos, meaning, _ = max(cands, key=lambda c: c[3])
                ordered = sorted(grammar, key=lambda a: a[0] != lemma)
                analyses = [f"{a[1]} {a[2]}".strip() for a in ordered if len(a) >= 3]
                g.lemma, g.meaning, g.found = lemma, meaning, True
                uniq = list(dict.fromkeys(analyses))
                g.grammar = " / ".join(uniq[:3]) if uniq else pos
                if len(uniq) > 3:
                    g.grammar += f" (+{len(uniq) - 3})"
            # A split is shown when DPD has no grammar for the form (a deconstructor-only
            # row, or headwords with empty grammar such as yadidaṃ → yad + idaṃ); the
            # headword's lemma and meaning stay on the Gloss as well.
            if decon and depth == 0 and not grammar:
                self._split(g, decon, depth)
        self.cache[key] = g
        return g

    def _split(self, g: Gloss, decon: list[str], depth: int) -> None:
        """The first of DPD's splits whose every part resolves. A split with an
        unresolved part is never printed; without one the Gloss keeps what it had."""
        for option in decon:
            parts = [self.gloss(p.strip(), depth + 1) for p in option.split("+")]
            if parts and all(p.found for p in parts):
                g.split, g.parts, g.found = option, parts, True
                return


def read_segments(mula: Path, only: str | None = None):
    """Yield (section, pali, english) from a mūla file's bold/italic line pairs.

    With `only` (e.g. "SN 56.11"), read just that sutta's `## SN 56.11: ...` section of a
    collection file.
    """
    section, pending = "", None
    inside = only is None
    for raw in mula.read_text(encoding="utf-8").splitlines():
        line = raw.rstrip()
        if m := SECTION.match(line):
            if only is not None:
                inside = m.group(1).startswith(f"{only}:")
            section = m.group(1)
            continue
        if not inside:
            continue
        if m := PALI_LINE.match(line):
            pending = m.group(1).rstrip("—").strip()
            continue
        if pending and (m := ENGLISH_LINE.match(line)):
            yield section, pending, m.group(1).strip()
            pending = None


def known_words(vault: Path) -> set[str]:
    f = vault / "study" / "Known Words.md"
    if not f.exists():
        return set()
    words = set()
    for line in f.read_text(encoding="utf-8").splitlines():
        line = line.strip().lstrip("-*").strip()
        if line and not line.startswith(("#", ">", "---")) and ":" not in line:
            words.add(normalize(line.split()[0]))
    return words


_MD_SPECIAL = re.compile(r"([\\`*_\[\]<>|!#~=$%{}^])")


def esc(s: str) -> str:
    """Source text as inert Markdown: no links, embeds, tags, HTML or table breaks.

    Every character Markdown or Obsidian gives a meaning to is backslash-escaped,
    and line breaks and control characters become spaces, so a line from a source
    file can only ever render as the text it is.
    """
    s = "".join(" " if (ord(c) < 32 or 0x7F <= ord(c) < 0xA0 or c in "\u2028\u2029") else c for c in s)
    return _MD_SPECIAL.sub(r"\\\1", s)


def yaml_str(s: str) -> str:
    """A front-matter value as one quoted scalar (JSON strings are valid YAML)."""
    return json.dumps(str(s), ensure_ascii=False)


def render(
    key: str, vault: Path, mula: Path, dpd: DPD, known: set[str], only: str | None = None
) -> str:
    sid = display_id(key)
    out: list[str] = []
    meta = mula.read_text(encoding="utf-8")
    if only:
        head = re.search(rf"^## {re.escape(only)}:\s*([^—\n]+)", meta, re.M)
        title = head.group(1).strip() if head else sid
    else:
        found = re.search(r"^title_pali:\s*(.+)$", meta, re.M)
        title = found.group(1).strip() if found else sid
    segs = list(read_segments(mula, only))
    total = unknown = 0
    body: list[str] = []
    current = None
    for section, pali, english in segs:
        section, pali, english = nfc(section), nfc(pali), nfc(english)
        if section != current:
            body.append(f"\n## {esc(section)}\n")
            current = section
        body.append(f"**{esc(pali)}**  \n*{esc(english)}*\n")
        rows = []
        seen = set()
        for w in WORD.findall(pali):
            n = normalize(w)
            if n in seen or n in known:
                continue
            seen.add(n)
            g = dpd.gloss(w)
            total += 1
            if not g.found:
                unknown += 1
            if g.split:
                parts = " + ".join(
                    f"{p.lemma or p.word} ({p.grammar or '?'})" for p in g.parts
                )
                meaning = "; ".join(p.meaning for p in g.parts if p.meaning)
                rows.append(f"> | {esc(w)} | {esc(g.split)} | {esc(parts)} | {esc(meaning)} |")
            elif g.found:
                form = f"{esc(g.lemma)} · {esc(g.grammar)}"
                rows.append(f"> | {esc(w)} | | {form} | {esc(g.meaning)} |")
            else:
                rows.append(f"> | {esc(w)} | | *not in DPD* | |")
        if rows:
            body.append("> [!note]- Words")
            body.append("> | Word | Split | Dictionary form · grammar | Meaning |")
            body.append("> |---|---|---|---|")
            body.extend(rows)
            body.append("")
    out.append("---")
    out.append(f"title: {yaml_str(sid + ' Study')}")
    out.append("type: study")
    out.append("generated: true")
    out.append(f"generator: pali-nlp {VERSION}")
    out.append(f"dpd_release: {yaml_str(dpd.release)}")
    out.append(f"source: {yaml_str(mula.relative_to(vault).as_posix())}")
    out.append(f"created: {date.today().isoformat()}")
    out.append("---\n")
    link = mula.stem if only else key
    out.append(f"[[Tipitaka]] › [[{link}|{sid}]] › Study\n")
    out.append(f"# 📖 {sid} — {esc(title)}: study page\n")
    out.append(
        "> [!info] How to read this page\n"
        "> Each Pāli line is followed by Bhante Sujato's English. Open **Words** under a line for "
        "each word's dictionary form, grammar and meaning (from the Digital Pāḷi Dictionary). "
        "**Split** shows merged words (sandhi) pulled apart. Words in "
        "[[Known Words]] are left out, so the page thins as you learn.\n"
        f"> *Generated by pali-nlp {VERSION} from DPD {esc(dpd.release)}. "
        "Do not edit by hand: it is regenerated. Grammar lists up to three possible "
        "readings (DPD's order, not chosen by context); (+n) means n more.*\n"
    )
    out.append(
        f"*{len(segs)} lines · {total} word notes · {unknown} not resolved by DPD*\n"
    )
    out.extend(body)
    out.append("\n---\n*Translation: Bhante Sujato (SuttaCentral), used with his permission. "
               "Dictionary: Digital Pāḷi Dictionary by Bodhirasa, CC BY-NC-SA 4.0.*")
    return "\n".join(out) + "\n"


def _inside(path: Path, root: Path) -> bool:
    """True if path is a regular file under root with no symlink anywhere on the way."""
    try:
        rel = path.relative_to(root)
    except ValueError:
        return False
    cur = root
    if root.is_symlink():
        return False
    for part in rel.parts:
        cur = cur / part
        if cur.is_symlink():
            return False
    return path.is_file() and path.resolve().is_relative_to(root.resolve())


def _named(root: Path, name: str) -> list[Path]:
    """Files under root called exactly name, not following symlinks."""
    found = []
    for dirpath, _dirs, files in os.walk(root, followlinks=False):
        if name in files:
            found.append(Path(dirpath) / name)
    return sorted(p for p in found if _inside(p, root))


def find_mula(vault: Path, key: str) -> tuple[Path, str | None]:
    """The sutta's own file, or its collection file plus the section to read."""
    root = vault / "mula"
    hits = _named(root, f"{key}.md") or _named(
        root, f"{key.replace('.', '_')}.md"  # SN/AN files: sn56_11.md
    )
    if hits:
        return hits[0], None
    if "." in key:  # SN 56.11 inside sn56.md
        coll = _named(root, f"{key.split('.')[0]}.md")
        sid = display_id(key)
        if coll and f"## {sid}:" in coll[0].read_text(encoding="utf-8"):
            return coll[0], sid
    sys.exit(f"pali-study: no mūla file for {display_id(key)} under {root}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="pali-study", description=__doc__.split("\n\n")[0])
    ap.add_argument("sutta", nargs="+", help="e.g. MN118, 'MN 118', SN56.11")
    ap.add_argument("--vault", type=Path, default=Path(os.environ.get("PALI_VAULT", DEFAULT_VAULT)))
    ap.add_argument("--dpd", type=Path, default=Path(os.environ.get("PALI_DPD", DEFAULT_DPD)))
    ap.add_argument("--stdout", action="store_true", help="print instead of writing the page")
    a = ap.parse_args(argv)
    key = sutta_key(" ".join(a.sutta))
    mula, only = find_mula(a.vault, key)
    page = render(key, a.vault, mula, DPD(a.dpd), known_words(a.vault), only)
    if a.stdout:
        sys.stdout.write(page)
        return 0
    study = a.vault / "study"
    dest = study / f"{display_id(key)} Study.md"
    if study.is_symlink() or dest.is_symlink() or (
        study.exists() and not study.resolve().is_relative_to(a.vault.resolve())
    ):
        sys.exit(f"pali-study: refusing to write through a symlink at {dest}")
    study.mkdir(parents=True, exist_ok=True)
    dest.write_text(page, encoding="utf-8")
    print(dest)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
