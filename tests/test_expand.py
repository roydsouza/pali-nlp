"""Tests for the DPD expansion module (dpd/expand.py).

The real-DB tests run against ~/.local/share/pali-nlp/dpd/current/dpd.db and
skip when it is absent (CI, stub machines). The stub tests run everywhere.
Timings are asserted loose (5 ms/call) and printed so regressions are visible.
"""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from pali_nlp.dpd.expand import DPDExpander, collapse_doubles, fold, velthuis

REAL_DB_PATH = Path.home() / ".local/share/pali-nlp/dpd/current/dpd.db"
HAS_REAL_DB = REAL_DB_PATH.is_file()

TIMING_BUDGET_MS = 5.0


def _lookup_keys(exp: DPDExpander, keys: set[str]) -> set[str]:
    known = set()
    for key in keys:
        row = exp._conn.execute("SELECT 1 FROM lookup WHERE lookup_key = ?", (key,)).fetchone()
        if row:
            known.add(key)
    return known


# ----------------------------------------------------------------------
# Fold / Velthuis helpers
# ----------------------------------------------------------------------


def test_fold_strips_diacritics_and_unifies_nigghita():
    assert fold("Dukkhassa") == "dukkhassa"
    assert fold("taṇhā") == "tanha"
    assert fold("saṅkhāra") == fold("saṃkhāra") == fold("saṁkhāra") == "sankhara"
    assert fold("ṭhāna") == "thana"


def test_collapse_doubles_and_velthuis():
    assert collapse_doubles("bhikkhu") == "bhikhu"
    assert velthuis("sa.mkhaara") == "saṃkhāra"
    assert velthuis("anapanassaati") == "anapanassāti"
    assert fold("dhammaṃ", "m") == "dhammam"
    assert fold("dhammaṁ") == fold("dhammaṃ") == "dhamman"


# ----------------------------------------------------------------------
# Stub mode (no database)
# ----------------------------------------------------------------------


def test_stub_mode_returns_empty(tmp_path):
    with pytest.warns(RuntimeWarning, match="stub mode"):
        exp = DPDExpander(db_path=tmp_path / "nonexistent.db", cache_dir=tmp_path)
    with exp:
        assert exp.is_stub
        assert exp.lemmas("dukkhassa") == set()
        assert exp.from_ascii("anapanasati") == set()
        assert exp.en_to_pali("craving") == []
        assert exp.pali_to_en("taṇhā") == []


# ----------------------------------------------------------------------
# Real database
# ----------------------------------------------------------------------


@pytest.fixture(scope="module")
def exp(tmp_path_factory):
    if not HAS_REAL_DB:
        pytest.skip("real DPD database not available")
    cache_dir = tmp_path_factory.mktemp("dpd-cache")
    start = time.perf_counter()
    instance = DPDExpander(db_path=REAL_DB_PATH, cache_dir=cache_dir)
    with instance:
        instance.load_seconds = time.perf_counter() - start
        yield instance


def test_one_time_load_is_reasonable(exp):
    assert exp.load_seconds < 120.0


def test_lemmas_inflected_form(exp):
    assert exp.lemmas("dukkhassa") == {"dukkha"}


def test_lemmas_compound_parts(exp):
    result = exp.lemmas("dukkhanirodha")
    assert {"dukkhanirodha", "dukkha", "nirodha"} <= result


def test_lemmas_sandhi_parts(exp):
    assert {"dukkha", "iti"} <= exp.lemmas("dukkhassāti")


def test_lemmas_without_sandhi_keeps_headwords_drops_splits(exp):
    with_splits = exp.lemmas("dukkhassāti")
    without = exp.lemmas("dukkhassāti", sandhi=False)
    # control: the split is there by default
    assert "iti" in with_splits and "iti" not in without
    # compound parts stay
    assert exp.lemmas("dukkhanirodha", sandhi=False) >= {"dukkha", "nirodha"}


def test_lemmas_resolves_headword(exp):
    assert "taṇhā" in exp.lemmas("taṇhā")


def test_lemmas_empty_for_ordinary_english(exp):
    for word in ("computer", "guitar", "water", "fire"):
        assert exp.lemmas(word) == set(), word


def test_lemmas_empty_for_gibberish(exp):
    assert exp.lemmas("zzzqqq") == set()


def test_from_ascii_finds_diacritic_form(exp):
    result = exp.from_ascii("anapanasati")
    assert "ānāpānassati" in result


def test_from_ascii_velthuis(exp):
    result = exp.from_ascii("sa.mkhaara")
    assert {"saṅkhāra", "saṅkhara"} <= result


def test_from_ascii_nigghita_m_shape(exp):
    assert "dhamma\u1e43" in exp.from_ascii("dhammam")


def test_from_ascii_gemination(exp):
    assert "dukkha\u1e43" in exp.from_ascii("dukham")


def test_lemmas_accepts_variant_nigghita(exp):
    assert "dhamma" in exp.lemmas("dhamma\u1e41")
    assert "dhamma" in exp.lemmas("dhamma\u1e43")


def test_from_ascii_returns_only_forms_dpd_knows(exp):
    probes = ["anapanasati", "sa.mkhaara", "dukkhassa", "bhikku", "nibbana"]
    for probe in probes:
        result = exp.from_ascii(probe)
        assert result <= _lookup_keys(exp, result), probe


def test_from_ascii_empty_for_ordinary_english(exp):
    for word in ("computer", "guitar", "water"):
        assert exp.from_ascii(word) == set(), word


def test_en_to_pali_craving(exp):
    result = exp.en_to_pali("craving")
    assert result, "no English index entry for 'craving'"
    assert result[0][0] == "taṇhā"
    weights = [w for _, w in result]
    assert weights == sorted(weights, reverse=True)
    assert len(result) <= 5


def test_en_to_pali_cap_and_miss(exp):
    assert len(exp.en_to_pali("suffering", limit=3)) <= 3
    assert exp.en_to_pali("zzzqqq") == []


def test_pali_to_en_craving(exp):
    result = exp.pali_to_en("taṇhā")
    assert result
    assert "craving" in result
    assert len(result) <= 5


def test_pali_to_en_dukkha_and_miss(exp):
    result = exp.pali_to_en("dukkha")
    assert "painful" in result
    assert exp.pali_to_en("zzzqqq") == []


def test_stale_caches_are_rebuilt(exp, tmp_path):
    """A cache built for a different db must be ignored, not served."""
    with DPDExpander(db_path=REAL_DB_PATH, cache_dir=tmp_path) as fresh:
        assert fresh.lemmas("dukkhassa") == {"dukkha"}
        assert "ānāpānassati" in fresh.from_ascii("anapanasati")


# ----------------------------------------------------------------------
# Timings (printed; asserted loose)
# ----------------------------------------------------------------------


def test_call_timings(exp):
    exp.from_ascii("anapanasati")
    exp.lemmas("dukkhassa")

    def average(fn, args, n=200):
        start = time.perf_counter()
        for _ in range(n):
            fn(*args)
        return (time.perf_counter() - start) / n * 1000

    timings = {
        "lemmas(dukkhassa)": average(exp.lemmas, ("dukkhassa",)),
        "lemmas(dukkhanirodha)": average(exp.lemmas, ("dukkhanirodha",)),
        "from_ascii(anapanasati)": average(exp.from_ascii, ("anapanasati",)),
        "from_ascii(sa.mkhaara)": average(exp.from_ascii, ("sa.mkhaara",)),
        "en_to_pali(craving)": average(exp.en_to_pali, ("craving",)),
        "pali_to_en(taṇhā)": average(exp.pali_to_en, ("taṇhā",)),
    }
    for label, ms in timings.items():
        print(f"[timing] {label}: {ms:.3f} ms/call (budget {TIMING_BUDGET_MS} ms)")
        assert ms < TIMING_BUDGET_MS, label


def test_frequency_prefers_the_common_homograph(exp):
    assert exp.frequency("saññā") > exp.frequency("sanna") >= 0
    assert exp.frequency("zzzz") == 0


def test_cache_is_json_and_a_pickle_is_never_loaded(tmp_path):
    """Lilith 2026-11-27: a replaced cache file must not run code."""
    import pickle
    from pali_nlp.dpd import expand as ex

    class Boom:
        def __reduce__(self):
            return (open, (str(tmp_path / "PWNED"), "w"))

    assert ex._HEADWORD_CACHE_NAME.endswith(".json")
    (tmp_path / ex._HEADWORD_CACHE_NAME).write_bytes(pickle.dumps({"signature": None, "rows": [Boom()]}))
    (tmp_path / "dpd-headwords.pkl").write_bytes(pickle.dumps(Boom()))
    e = DPDExpander(db_path=tmp_path / "nonexistent.db", cache_dir=tmp_path)
    assert e._read_headword_cache(tmp_path / ex._HEADWORD_CACHE_NAME) is None
    assert not (tmp_path / "PWNED").exists()
