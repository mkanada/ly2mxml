"""Correção 09: textos, andamentos, segno, coda e "D.C."."""
import pytest

from conftest import piano, xml_de


def palavras(raiz):
    return [w.text for w in raiz.iter("words")]


@pytest.mark.lilypond
def test_texto_numa_pausa_invisivel(tmp_path):
    raiz = xml_de(piano("c'2 d'", "c1", "\\new Dynamics { s4 s4_\"dolce\" s2 }"), tmp_path)
    assert palavras(raiz) == ["dolce"]


@pytest.mark.lilypond
def test_andamento_com_metronomo(tmp_path):
    raiz = xml_de(piano("\\tempo \"Andante\" 4. = 66 \\time 6/8 c'2. | \\tempo \"Vivo\" c'2.", "c2. | c2."),
                  tmp_path)
    textos = palavras(raiz)
    assert textos[0].startswith("Andante") and textos[-1] == "Vivo"
    m, = raiz.iter("metronome")
    assert m.findtext("beat-unit") == "quarter" and m.find("beat-unit-dot") is not None
    assert m.findtext("per-minute") == "66"


@pytest.mark.lilypond
def test_andamento_so_para_o_midi_nao_aparece(tmp_path):
    raiz = xml_de(piano("\\set Score.tempoHideNote = ##t \\tempo 4 = 100 c'1", "c1"), tmp_path)
    assert not list(raiz.iter("metronome")) and not palavras(raiz)


@pytest.mark.lilypond
def test_segno_coda_e_da_capo(tmp_path):
    raiz = xml_de(piano("\\segnoMark 1 c'1 | \\codaMark 1 c'1 | c'2 d' \\jump \"D.C. al Fine\" | c'1",
                        "c1 | c1 | c1 | c1"), tmp_path)
    compassos = list(raiz.iter("measure"))
    assert compassos[0].find(".//segno") is not None and compassos[1].find(".//coda") is not None
    assert [w.text for w in compassos[2].iter("words")] == ["D.C. al Fine"]


@pytest.mark.lilypond
def test_glifo_dentro_do_texto(tmp_path):
    raiz = xml_de(piano("c'2 d'^\\markup { al \\musicglyph \"scripts.segno\" }", "c1"), tmp_path)
    assert palavras(raiz) == ["al"] and raiz.find(".//segno") is not None
