"""pali-study: segment parsing, normalization and rendering against a tiny fake DPD."""

import json
import sqlite3

import pytest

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
    assert 'source: "mula/sutta/x/mn1.md"' in page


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


# --- Lilith's block, 2026-11-27 -------------------------------------------

@pytest.mark.parametrize("bad", ["../../outside/secret", "mn*", "mn1/../../x", "mn[1]", "", "mn1.md"])
def test_sutta_key_refuses_paths_and_globs(bad):
    with pytest.raises(SystemExit):
        study.sutta_key(bad)


def test_find_mula_ignores_symlinks(tmp_path):
    vault = tmp_path / "v"
    (vault / "mula").mkdir(parents=True)
    outside = tmp_path / "secret.md"
    outside.write_text("SECRET")
    (vault / "mula" / "mn1.md").symlink_to(outside)
    with pytest.raises(SystemExit):
        study.find_mula(vault, "mn1")
    real = tmp_path / "elsewhere"
    (real / "deep").mkdir(parents=True)
    (real / "deep" / "mn2.md").write_text("SECRET")
    (vault / "mula" / "linkdir").symlink_to(real)
    with pytest.raises(SystemExit):
        study.find_mula(vault, "mn2")


def test_source_text_is_inert(tmp_path):
    _fake_dpd(tmp_path / "d.db")
    vault = tmp_path / "v"
    mula = vault / "mula" / "mn1.md"
    mula.parent.mkdir(parents=True)
    mula.write_text(
        "---\ntitle_pali: Nice ![[Secrets]]\n---\n## Opening\n\n"
        "**sati ![[Embed]]**  \n*mind [[Note]] <b>x</b> #tag*\n"
    )
    page = study.render("mn1", vault, mula, study.DPD(tmp_path / "d.db"), set())
    for live in ("![[Embed]]", "[[Note]]", "![[Secrets]]", "<b>", " #tag"):
        assert live not in page
    assert "\\[\\[Note\\]\\]" in page


def test_release_value_cannot_add_frontmatter_keys(tmp_path):
    _fake_dpd(tmp_path / "d.db")
    db = sqlite3.connect(tmp_path / "d.db")
    db.execute("update db_info set value=? where key='dpd_release_version'", ("1\nhacked: true",))
    db.commit()
    db.close()
    vault = tmp_path / "v"
    mula = vault / "mula" / "mn1.md"
    mula.parent.mkdir(parents=True)
    mula.write_text("## Opening\n\n**Evaṁ**  \n*Thus.*\n")
    page = study.render("mn1", vault, mula, study.DPD(tmp_path / "d.db"), set())
    front = page.split("---")[1]
    assert "\nhacked: true" not in front
    assert 'dpd_release: "1\\nhacked: true"' in front


def test_main_refuses_symlinked_study_dir(tmp_path, monkeypatch):
    _fake_dpd(tmp_path / "d.db")
    vault = tmp_path / "v"
    (vault / "mula").mkdir(parents=True)
    (vault / "mula" / "mn1.md").write_text("## Opening\n\n**Evaṁ**  \n*Thus.*\n")
    outside = tmp_path / "out"
    outside.mkdir()
    (vault / "study").symlink_to(outside)
    with pytest.raises(SystemExit):
        study.main(["mn1", "--vault", str(vault), "--dpd", str(tmp_path / "d.db")])
    assert not any(outside.iterdir())


def test_unicode_line_separators_become_spaces():
    assert "\u2028" not in study.esc("a\u2028# b\u2029c")
    assert study.esc("a\u2028# b") == "a \\# b"


def test_decomposed_input_tokenizes_as_one_word(tmp_path):
    """Lilith 2026-11-27: a + U+0304 split the word in two before NFC."""
    import unicodedata
    _fake_dpd(tmp_path / "d.db")
    vault = tmp_path / "v"
    mula = vault / "mula" / "mn1.md"
    mula.parent.mkdir(parents=True)
    decomposed = unicodedata.normalize("NFD", "Evāhaṁ")
    assert decomposed != "Evāhaṁ"
    mula.write_text(f"## Opening\n\n**{decomposed}**  \n*Thus I.*\n")
    page = study.render("mn1", vault, mula, study.DPD(tmp_path / "d.db"), set())
    assert "evaṃ + ahaṃ" in page
    assert "not in DPD" not in page


def test_partial_split_is_never_printed(tmp_path):
    _fake_dpd(tmp_path / "d.db")
    db = sqlite3.connect(tmp_path / "d.db")
    db.execute("insert into lookup values (?,?,?,?)",
               ("evaxyz", "", "", json.dumps(["evaṃ + xyz"])))
    db.execute("insert into lookup values (?,?,?,?)",
               ("ahevaṃ", "", "", json.dumps(["aha + qqq", "ahaṃ + evaṃ"])))
    db.commit()
    db.close()
    d = study.DPD(tmp_path / "d.db")
    g = d.gloss("evaxyz")
    assert (g.found, g.split) == (False, "")
    g2 = d.gloss("ahevaṃ")
    assert (g2.found, g2.split) == (True, "ahaṃ + evaṃ")


def test_headwords_without_grammar_still_show_the_split(tmp_path):
    """Minerva 2026-11-27: yadidaṃ has a headword, empty grammar and a deconstructor."""
    _fake_dpd(tmp_path / "d.db")
    db = sqlite3.connect(tmp_path / "d.db")
    db.execute("insert into dpd_headwords values (?,?,?,?,?,?)", (9, "yadidaṃ", "ind", "that is", "", 300))
    db.execute("insert into lookup values (?,?,?,?)", ("yad", "[3]", json.dumps([["yad", "pron", "nt nom sg"]]), ""))
    db.execute("insert into lookup values (?,?,?,?)", ("idaṃ", "[3]", json.dumps([["idaṃ", "pron", "nt nom sg"]]), ""))
    db.execute("insert into lookup values (?,?,?,?)", ("yadidaṃ", "[9]", "", json.dumps(["yad + idaṃ"])))
    db.commit()
    db.close()
    g = study.DPD(tmp_path / "d.db").gloss("yadidaṃ")
    assert g.split == "yad + idaṃ" and g.found
    assert g.lemma == "yadidaṃ" and g.meaning == "that is"
