"""pali-study: segment parsing, normalization and rendering against a tiny fake DPD."""

import json
import sqlite3

from pali_nlp.scripts import study


def _fake_dpd(path):
    db = sqlite3.connect(path)
    db.execute("create table db_info (key text, value text)")
    db.execute("insert into db_info values ('dpd_release_version', 'test')")
    db.execute(
        "create table lookup (lookup_key text primary key, headwords text, "
        "grammar text, deconstructor text)"
    )
    db.execute(
        "create table dpd_headwords (id int, lemma_1 text, pos text, meaning_1 text, "
        "meaning_2 text, ebt_count int)"
    )
    db.executemany(
        "insert into dpd_headwords values (?,?,?,?,?,?)",
        [(1, "aha 1.1", "nt", "day", "", 50), (2, "ahaṃ", "pron", "I", "", 9000),
         (3, "evaṃ", "ind", "thus", "", 5000)],
    )
    db.executemany(
        "insert into lookup values (?,?,?,?)",
        [("ahaṃ", "[1, 2]", json.dumps([["aha", "noun", "nt nom sg"],
                                        ["ahaṃ", "pron", "1st nom sg"]]), ""),
         ("evaṃ", "[3]", json.dumps([["evaṃ", "ind", ""]]), ""),
         ("evāhaṃ", "", "", json.dumps(["evaṃ + ahaṃ"]))],
    )
    db.commit()
    db.close()


def test_normalize_and_keys():
    assert study.normalize("Evaṁ") == "evaṃ"
    assert study.sutta_key("MN 118") == "mn118"
    assert study.display_id("sn56.11") == "SN 56.11"


def test_word_regex_keeps_capital_diacritics():
    assert study.WORD.findall("Ānāpānassati, bhikkhave—") == ["Ānāpānassati", "bhikkhave"]


def test_most_frequent_headword_wins(tmp_path):
    _fake_dpd(tmp_path / "d.db")
    g = study.DPD(tmp_path / "d.db").gloss("ahaṁ")
    assert (g.lemma, g.meaning) == ("ahaṃ", "I")
    assert g.grammar.startswith("pron 1st nom sg")


def test_render_page(tmp_path):
    _fake_dpd(tmp_path / "d.db")
    vault = tmp_path / "v"
    mula = vault / "mula" / "sutta" / "x" / "mn1.md"
    mula.parent.mkdir(parents=True)
    mula.write_text("---\ntitle_pali: Test Sutta\n---\n## Opening\n\n**Evāhaṁ**  \n*Thus I.*\n")
    page = study.render("mn1", vault, mula, study.DPD(tmp_path / "d.db"), set())
    assert "**Evāhaṁ**" in page and "*Thus I.*" in page
    assert "evaṃ + ahaṃ" in page
    assert "source: mula/sutta/x/mn1.md" in page


def test_sutta_inside_collection_file(tmp_path):
    _fake_dpd(tmp_path / "d.db")
    vault = tmp_path / "v"
    coll = vault / "mula" / "sutta" / "sn" / "sn56.md"
    coll.parent.mkdir(parents=True)
    coll.write_text(
        "## SN 56.10: Other — *x*\n\n**Ahaṁ**  \n*I (wrong sutta).*\n"
        "## SN 56.11: Wheel — *y*\n\n**Evaṁ**  \n*Thus.*\n"
    )
    mula, only = study.find_mula(vault, "sn56.11")
    assert (mula, only) == (coll, "SN 56.11")
    page = study.render("sn56.11", vault, mula, study.DPD(tmp_path / "d.db"), set(), only)
    assert "*Thus.*" in page and "wrong sutta" not in page
    assert "SN 56.11 — Wheel" in page
