"""DPD expansion module for Iris Phase 1 meaning-search (read-only, stdlib + sqlite3 only).

Built for Galena's request (bell 20261114T154334): Samira's search fails exactly
where DPD helps — inflected Pāḷi 0/8, Pāḷi typed without diacritics 2/8,
English→Pāḷi 2/10 (Iris.md §7.1). This module expands a search token against
the Digital Pāḷi Dictionary database so the search can hit those cases.

Database: ``~/.local/share/pali-nlp/dpd/current/dpd.db`` (override with
``db_path=`` or ``$PALI_DPD``), always opened read-only via a ``mode=ro`` URI.
Two tables are used:

``lookup`` (1.28M rows, PK on ``lookup_key``)
    ``headwords``  JSON list of ``dpd_headwords.id`` for the inflected form
    ``grammar``    JSON list of ``[headword, pos, inflection]``
    ``deconstructor`` JSON list of sandhi decompositions ``"part + part"``
    ``epd``        JSON list of ``[pāḷi_lemma, pos, english_gloss]`` for
                   English lookup keys (the English→Pāḷi index)
``dpd_headwords`` (89,763 rows)
    ``lemma_1`` (``"dukkha 3"`` → clean lemma ``"dukkha"``), ``pos``,
    ``meaning_1``, ``ebt_count`` (EBT frequency), ``construction`` and
    ``compound_type`` (a compound's split, e.g. ``"dukkha + nirodha"``)

The four functions Galena asked for (methods of :class:`DPDExpander`):

``lemmas(token) -> set[str]``
    DPD lemma(s) for a Pāḷi word form, plus the parts of each lemma's
    compound construction (``dukkhanirodha`` → ``dukkha``, ``nirodha``) and of
    each sandhi deconstruction (``dukkhassāti`` → ``dukkha``, ``iti``).
    Empty for words DPD does not treat as Pāḷi.

``from_ascii(token) -> set[str]``
    Diacritic-bearing lookup keys DPD actually knows for an ASCII or Velthuis
    spelling (``anapanasati`` → ``ānāpānassati``, ``sa.mkhaara`` →
    ``saṃkhāra``). Backed by a folded-key table (built once, cached in
    ``~/.cache/pali-nlp``) that indexes every lookup key four ways: folded
    with nigghahita → n and → m, each also gemination-collapsed — so it
    resolves ṃ/ṅ variants, doubled consonants and Velthuis marks without
    inventing anything. Inputs with the ṁ variant (DPD uses ṃ only) are
    normalized first. It never returns a form that is not a key in the
    ``lookup`` table, and drops keys identical to the input itself.

``en_to_pali(word, limit=5) -> list[(lemma, weight)]``
    Pāḷi lemmas from the English index for an English word (``craving`` →
    ``taṇhā``), best first. ``weight`` is a score whose descending order is
    the ranking: a gloss-relevance bucket (exact first gloss 2, any gloss 1,
    else 0) × 1000 + ``min(ebt_count, 999)``.

``pali_to_en(lemma, limit=5) -> list[str]``
    Short English meanings for a Pāḷi lemma, split out of ``meaning_1`` into
    ``;``-segments, best-frequency first, capped.

Costs: after the one-time load (headword map from cache ≈ 0.15 s, cold ≈ 5 s;
fold table built once ≈ 5 s and then read on demand) every call is a handful
of indexed queries and dict lookups, well under a tenth of a millisecond.
The caches live in ``~/.cache/pali-nlp`` (≈ 10 MB JSON + ≈ 230 MB fold
table) and are keyed to the database file's mtime and size, rebuilding
themselves when DPD is updated; if the cache directory is not writable the
module falls back to an in-memory table and keeps working.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import unicodedata
import warnings
from dataclasses import dataclass
from pathlib import Path

__all__ = ["DPDExpander", "Headword", "collapse_doubles", "fold", "normalize_nigghita", "velthuis"]

DEFAULT_DB_PATH = Path.home() / ".local/share/pali-nlp/dpd/current/dpd.db"
DEFAULT_CACHE_DIR = Path.home() / ".cache/pali-nlp"

_CACHE_VERSION = 3
_FOLD_CACHE_NAME = "dpd-fold.sqlite"
_HEADWORD_CACHE_NAME = "dpd-headwords.json"
_EXACT_N = 0
_EXACT_M = 1
_COLLAPSED_N = 2
_COLLAPSED_M = 3
_MAX_DEPTH = 2
_CHUNK = 50_000

_NIGGHITA_MAP = {0x1E43: "n", 0x1E41: "n"}
_VELTHUIS = (
    ("~n", "\u00f1"),
    (".m", "\u1e43"),
    (".n", "\u1e47"),
    (".t", "\u1e6d"),
    (".d", "\u1e0d"),
    (".s", "\u1e63"),
    (".l", "\u1e37"),
    (".r", "\u1e5b"),
    (".h", "\u1e25"),
    ("aa", "\u0101"),
    ("ii", "\u012b"),
    ("uu", "\u016b"),
)
_NUMBERED = re.compile(r"\s+[0-9.]+$")
_PARENS = re.compile(r"\s*\([^)]*\)")


def fold(text: str, nigghahita: str = "n") -> str:
    """Reduce Pāḷi to a foldable ASCII key: marks stripped, lowercase.

    The nigghahita (ṃ/ṁ) folds to *n* by default so that DPD's ``saṅkhāra``
    and a user's ``saṃkhāra`` fold to the same key; ``fold(text, "m")`` keeps
    an *m*-shaped key so ASCII ``dhammam`` finds DPD's ``dhammaṃ``.
    """
    table = {0x1E43: nigghahita, 0x1E41: nigghahita}
    text = text.lower().translate(str.maketrans(table))
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def normalize_nigghita(text: str) -> str:
    """DPD spells the nigghahita ṃ (U+1E43) only; accept ṁ (U+1E41) as the same letter."""
    return text.replace("\u1e41", "\u1e43")


def collapse_doubles(text: str) -> str:
    """Remove gemination (``bhikkhu`` → ``bhiku``) for doubled-consonant-tolerant matching."""
    return "".join(c for i, c in enumerate(text) if i == 0 or c != text[i - 1])


def velthuis(text: str) -> str:
    """Decode Velthuis transliteration (``sa.mkhaara`` → ``saṃkhāra``)."""
    for src, dst in _VELTHUIS:
        if src in text:
            text = text.replace(src, dst)
    return text


def clean_lemma(lemma_1: str) -> str:
    """``"dukkha 3"`` / ``"dhamma 1.01"`` → ``"dukkha"`` / ``"dhamma"``."""
    return _NUMBERED.sub("", lemma_1).strip()


@dataclass(frozen=True)
class Headword:
    id: int
    lemma: str
    pos: str
    meaning_1: str
    ebt_count: int
    construction: str
    compound_type: str

    @property
    def compound_parts(self) -> list[str]:
        if not self.compound_type or not self.construction:
            return []
        return [p.strip() for p in self.construction.split("+") if p.strip()]


def _default_db_path() -> Path:
    env = os.environ.get("PALI_DPD")
    return Path(env) if env else DEFAULT_DB_PATH


def _default_cache_dir() -> Path:
    env = os.environ.get("PALI_NLP_CACHE")
    return Path(env) if env else DEFAULT_CACHE_DIR


class DPDExpander:
    """Read-only DPD expansion. ``with DPDExpander() as exp: exp.lemmas("dukkhassa")``."""

    def __init__(
        self, db_path: Path | str | None = None, cache_dir: Path | str | None = None
    ) -> None:
        self._db_path = Path(db_path) if db_path else _default_db_path()
        self._cache_dir = Path(cache_dir) if cache_dir else _default_cache_dir()
        self._conn: sqlite3.Connection | None = None
        self._fold_conn: sqlite3.Connection | None = None
        self._by_id: dict[int, Headword] = {}
        self._by_lemma: dict[str, list[int]] = {}
        self._db_stat: tuple[int, int] | None = None
        self._stub = not self._db_path.is_file()
        if self._stub:
            warnings.warn(
                f"DPD database not found at {self._db_path}. "
                "Expander running in stub mode — all lookups return empty.",
                RuntimeWarning,
                stacklevel=2,
            )

    def __enter__(self) -> DPDExpander:
        if not self._stub:
            self._conn = sqlite3.connect(f"file:{self._db_path}?mode=ro", uri=True)
            self._load_headwords()
        return self

    def __exit__(self, *_) -> None:
        self.close()

    def close(self) -> None:
        if self._conn:
            self._conn.close()
            self._conn = None
        if self._fold_conn:
            self._fold_conn.close()
            self._fold_conn = None
        self._by_id.clear()
        self._by_lemma.clear()

    @property
    def is_stub(self) -> bool:
        return self._stub

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def lemmas(self, token: str, _depth: int = 0, sandhi: bool = True) -> set[str]:
        """DPD lemma(s) for a Pāḷi word form, plus compound and sandhi parts.

        ``sandhi=False`` leaves out the deconstructor's splits, which for an inflected form can
        misread its ending as a word (``dukkhassa`` → ``dukkha + assa``)."""
        token = normalize_nigghita(token.strip())
        if not token or self._stub or self._conn is None:
            return set()
        out: set[str] = set()
        row = self._conn.execute(
            "SELECT headwords, grammar, deconstructor FROM lookup WHERE lookup_key = ?", (token,)
        ).fetchone()
        if row is None and token != token.lower():
            token = token.lower()
            row = self._conn.execute(
                "SELECT headwords, grammar, deconstructor FROM lookup WHERE lookup_key = ?",
                (token,),
            ).fetchone()
        ids: list[int] = []
        grammar_headwords: list[str] = []
        decompositions: list[str] = []
        if row is not None:
            ids = _id_list(row[0])
            grammar_headwords = _grammar_headwords(row[1])
            decompositions = _decompositions(row[2])
        if not ids and not grammar_headwords:
            ids = self._by_lemma.get(token, [])
        for headword in grammar_headwords:
            out.add(headword)
        for i in ids:
            record = self._by_id.get(i)
            if record is None:
                continue
            out.add(record.lemma)
            out.update(record.compound_parts)
        if sandhi and decompositions and _depth < _MAX_DEPTH:
            for decomposition in decompositions:
                for part in (p.strip() for p in decomposition.split("+")):
                    if part and part not in out:
                        out |= self.lemmas(part, _depth=_depth + 1)
        return out

    def from_ascii(self, token: str, limit: int = 20) -> set[str]:
        """Diacritic-bearing lookup keys DPD knows for an ASCII/Velthuis spelling.

        Keys identical to the input itself are dropped: expansion is meant to
        add forms the searcher does not already have. Both fold shapes are
        searched (nigghahita → n and → m), then gemination-collapsed ones.
        """
        token = normalize_nigghita(token.strip())
        if not token or self._stub or self._conn is None:
            return set()
        pairs: list[tuple[str, str]] = []
        for text in (velthuis(token), token):
            pair = (fold(text), fold(text, "m"))
            if pair not in pairs:
                pairs.append(pair)
        out: set[str] = set()
        for fn, fm in pairs:
            out.update(self._fold_lookup(_EXACT_N, fn))
            out.update(self._fold_lookup(_EXACT_M, fm))
        for fn, fm in pairs:
            out.update(self._fold_lookup(_COLLAPSED_N, collapse_doubles(fn)))
            out.update(self._fold_lookup(_COLLAPSED_M, collapse_doubles(fm)))
        out.discard(token)
        if len(out) <= limit:
            return out
        return {k for k in sorted(out)[:limit]}

    def en_to_pali(self, word: str, limit: int = 5) -> list[tuple[str, int]]:
        """Pāḷi lemmas from DPD's English index, best first, as (lemma, weight)."""
        word = word.strip().lower()
        if not word or self._stub or self._conn is None:
            return []
        row = self._conn.execute(
            "SELECT epd FROM lookup WHERE lookup_key = ? AND epd != ''", (word,)
        ).fetchone()
        if row is None:
            return []
        entries = json.loads(row[0])
        scored: dict[str, tuple[int, int]] = {}
        for position, entry in enumerate(entries):
            if not isinstance(entry, list) or len(entry) < 1 or not entry[0]:
                continue
            lemma = entry[0]
            gloss = entry[2] if len(entry) > 2 else ""
            segments = [_PARENS.sub("", s).strip().lower() for s in gloss.split(";")]
            segments = [s for s in segments if s]
            first = segments[0] if segments else ""
            if first == word:
                bucket = 2
            elif word in segments:
                bucket = 1
            else:
                bucket = 0
            weight = bucket * 1000 + min(max(self._ebt_count(lemma), 0), 999)
            score, best_position = scored.get(lemma, (0, len(entries)))
            if weight > score or (weight == score and position < best_position):
                scored[lemma] = (weight, position)
        ranked = sorted(scored.items(), key=lambda item: (-item[1][0], item[1][1]))
        return [(lemma, weight) for lemma, (weight, _) in ranked[:limit]]

    def pali_to_en(self, lemma: str, limit: int = 5) -> list[str]:
        """Short English meanings for a Pāḷi lemma, from ``dpd_headwords.meaning_1``."""
        lemma = normalize_nigghita(lemma.strip())
        if not lemma or self._stub:
            return []
        ids = self._by_lemma.get(lemma) or self._by_lemma.get(lemma.lower()) or []
        ids = sorted(ids, key=lambda i: self._by_id[i].ebt_count, reverse=True)
        out: list[str] = []
        seen: set[str] = set()
        for i in ids:
            for segment in self._by_id[i].meaning_1.split(";"):
                segment = segment.strip()
                if segment and segment not in seen:
                    seen.add(segment)
                    out.append(segment)
                    if len(out) >= limit:
                        return out
        return out

    def frequency(self, lemma: str) -> int:
        """Occurrences of a lemma in the early texts (DPD ``ebt_count``); 0 if unknown."""
        return self._ebt_count(normalize_nigghita(lemma.strip()))

    # ------------------------------------------------------------------
    # Internals: headword map
    # ------------------------------------------------------------------

    def _load_headwords(self) -> None:
        assert self._conn is not None
        try:
            self._db_stat = (
                self._db_path.stat().st_mtime_ns,
                self._db_path.stat().st_size,
            )
        except OSError:
            self._db_stat = None
        cache_path = self._cache_dir / _HEADWORD_CACHE_NAME
        rows = self._read_headword_cache(cache_path)
        if rows is None:
            rows = self._conn.execute(
                "SELECT id, lemma_1, pos, meaning_1, ebt_count, construction, compound_type"
                " FROM dpd_headwords"
            ).fetchall()
            self._write_headword_cache(cache_path, rows)
        self._build_headword_maps(rows)

    def _build_headword_maps(self, rows) -> None:
        for row in rows:
            record = Headword(
                id=row[0],
                lemma=clean_lemma(row[1]),
                pos=row[2] or "",
                meaning_1=row[3] or "",
                ebt_count=row[4] or 0,
                construction=row[5] or "",
                compound_type=row[6] or "",
            )
            self._by_id[record.id] = record
            self._by_lemma.setdefault(record.lemma, []).append(record.id)

    def _cache_signature(self) -> tuple | None:
        if self._db_stat is None:
            return None
        return (_CACHE_VERSION, str(self._db_path), self._db_stat[0], self._db_stat[1])

    def _read_headword_cache(self, cache_path: Path):
        try:
            if not cache_path.is_file():
                return None
            # JSON, never pickle: a cache file someone else could replace must not
            # be able to run code when it is loaded.
            with cache_path.open("r", encoding="utf-8") as fh:
                payload = json.load(fh)
            sig = self._cache_signature()
            if not isinstance(payload, dict) or sig is None or payload.get("signature") != list(sig):
                return None
            rows = payload.get("rows")
            if not isinstance(rows, list) or not all(
                isinstance(r, list) and len(r) == 7 for r in rows
            ):
                return None
            return [tuple(r) for r in rows]
        except (OSError, ValueError, KeyError):
            return None

    def _write_headword_cache(self, cache_path: Path, rows) -> None:
        try:
            self._cache_dir.mkdir(parents=True, exist_ok=True)
            tmp = cache_path.with_suffix(f".tmp-{os.getpid()}")
            with tmp.open("w", encoding="utf-8") as fh:
                json.dump({"signature": list(self._cache_signature() or ()), "rows": [list(r) for r in rows]}, fh, ensure_ascii=False)
            os.replace(tmp, cache_path)
        except OSError:
            pass

    # ------------------------------------------------------------------
    # Internals: folded-key table
    # ------------------------------------------------------------------

    def _fold_lookup(self, kind: int, key: str) -> list[str]:
        conn = self._ensure_fold_cache()
        if conn is None:
            return []
        rows = conn.execute(
            "SELECT key FROM fold WHERE kind = ? AND fold = ?", (kind, key)
        ).fetchall()
        return [r[0] for r in rows]

    def _ensure_fold_cache(self) -> sqlite3.Connection | None:
        if self._fold_conn is not None:
            return self._fold_conn
        target = self._cache_dir / _FOLD_CACHE_NAME
        self._fold_conn = self._open_fold_cache(target)
        if self._fold_conn is None:
            self._fold_conn = self._build_fold_cache(target)
        return self._fold_conn

    def _open_fold_cache(self, target: Path) -> sqlite3.Connection | None:
        try:
            if not target.is_file():
                return None
            conn = sqlite3.connect(f"file:{target}?mode=ro", uri=True)
            rows = dict(conn.execute("SELECT name, value FROM meta"))
            expected = {
                "version": str(_CACHE_VERSION),
                "db_path": str(self._db_path),
                "db_mtime_ns": str(self._db_stat[0] if self._db_stat else 0),
                "db_size": str(self._db_stat[1] if self._db_stat else 0),
            }
            if rows != expected:
                conn.close()
                return None
            return conn
        except (OSError, sqlite3.Error):
            return None

    def _build_fold_cache(self, target: Path) -> sqlite3.Connection | None:
        assert self._conn is not None
        tmp = target.with_name(f"{target.name}.tmp-{os.getpid()}")
        conn: sqlite3.Connection | None = None
        try:
            self._cache_dir.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(str(tmp))
            conn.execute(
                "CREATE TABLE fold (fold TEXT NOT NULL, kind INTEGER NOT NULL, key TEXT NOT NULL)"
            )
            conn.execute("CREATE TABLE meta (name TEXT PRIMARY KEY, value TEXT)")
            conn.executemany(
                "INSERT INTO meta (name, value) VALUES (?, ?)",
                [
                    ("version", str(_CACHE_VERSION)),
                    ("db_path", str(self._db_path)),
                    ("db_mtime_ns", str(self._db_stat[0] if self._db_stat else 0)),
                    ("db_size", str(self._db_stat[1] if self._db_stat else 0)),
                ],
            )
            self._populate_fold_table(conn)
            conn.execute("CREATE INDEX fold_main ON fold (fold, kind, key)")
            conn.commit()
            conn.close()
            os.replace(tmp, target)
        except (OSError, sqlite3.Error):
            if conn is not None:
                conn.close()
            conn = None
            try:
                os.remove(tmp)
            except OSError:
                pass
            return self._in_memory_fold_cache()
        conn = sqlite3.connect(f"file:{target}?mode=ro", uri=True)
        return conn

    def _in_memory_fold_cache(self) -> sqlite3.Connection:
        conn = sqlite3.connect(":memory:")
        conn.execute(
            "CREATE TABLE fold (fold TEXT NOT NULL, kind INTEGER NOT NULL, key TEXT NOT NULL)"
        )
        self._populate_fold_table(conn)
        conn.execute("CREATE INDEX fold_main ON fold (fold, kind, key)")
        return conn

    def _populate_fold_table(self, conn: sqlite3.Connection) -> None:
        assert self._conn is not None
        batch: list[tuple[str, int, str]] = []

        def flush() -> None:
            if batch:
                conn.executemany("INSERT INTO fold (fold, kind, key) VALUES (?, ?, ?)", batch)
                batch.clear()

        for (key,) in self._conn.execute("SELECT lookup_key FROM lookup"):
            fn = fold(key)
            if not fn:
                continue
            fm = fold(key, "m")
            batch.append((fn, _EXACT_N, key))
            if fm != fn:
                batch.append((fm, _EXACT_M, key))
            cn = collapse_doubles(fn)
            if cn != fn:
                batch.append((cn, _COLLAPSED_N, key))
            cm = collapse_doubles(fm)
            if cm != fm:
                batch.append((cm, _COLLAPSED_M, key))
            if len(batch) >= _CHUNK:
                flush()
        flush()

    def _ebt_count(self, lemma: str) -> int:
        return max((self._by_id[i].ebt_count for i in self._by_lemma.get(lemma, [])), default=0)


def _id_list(raw: str) -> list[int]:
    try:
        parsed = json.loads(raw) if raw else []
    except json.JSONDecodeError:
        return []
    if not isinstance(parsed, list):
        return []
    return [i for i in parsed if isinstance(i, int)]


def _grammar_headwords(raw: str) -> list[str]:
    try:
        parsed = json.loads(raw) if raw else []
    except json.JSONDecodeError:
        return []
    if not isinstance(parsed, list):
        return []
    out = []
    for entry in parsed:
        if isinstance(entry, list) and entry and isinstance(entry[0], str) and entry[0]:
            out.append(entry[0])
    return out


def _decompositions(raw: str) -> list[str]:
    try:
        parsed = json.loads(raw) if raw else []
    except json.JSONDecodeError:
        return []
    if not isinstance(parsed, list):
        return []
    return [d for d in parsed if isinstance(d, str) and d]
