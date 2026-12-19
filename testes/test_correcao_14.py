"""Correção 14: quiálteras."""
import pytest

from conftest import piano, xml_de


def quialteras(raiz):
    return [(t.get("type"), t.get("show-number")) for t in raiz.iter("tuplet")]


@pytest.mark.lilypond
def test_uma_por_grupo(tmp_path):
    raiz = xml_de(piano("\\tuplet 3/2 { c'8 d' e' } \\tuplet 3/2 { c' d' e' } c'2", "c1"), tmp_path)
    assert quialteras(raiz) == [("start", None), ("stop", None)] * 2


@pytest.mark.lilypond
def test_numero_escondido(tmp_path):
    raiz = xml_de(piano("\\tuplet 3/2 { c'8 d' e' } \\omit TupletNumber \\tuplet 3/2 { c' d' e' } c'2", "c1"),
                  tmp_path)
    assert quialteras(raiz) == [("start", None), ("stop", None), ("start", "none"), ("stop", None)]


@pytest.mark.lilypond
def test_pausa_invisivel_dentro_da_quialtera(tmp_path):
    raiz = xml_de(piano("c'1", "<< { \\tuplet 3/2 { c8 s d } e4 f2 } \\\\ { c,1 } >>"), tmp_path)
    assert quialteras(raiz) == [("start", None), ("stop", None)]
    divisoes = int(raiz.findtext(".//divisions"))
    assert [int(n.findtext("duration")) * 3 for n in raiz.iter("note")
            if n.find("time-modification") is not None] == [divisoes] * 3


@pytest.mark.lilypond
def test_duracao_com_escala_guarda_a_figura(tmp_path):
    raiz = xml_de(piano("c'4*2/3 d'4*2/3 e'4*2/3 c'2", "c1"), tmp_path)
    notas = [n for n in raiz.iter("note") if n.findtext("staff") == "1"]
    assert [n.findtext("type") for n in notas] == ["quarter"] * 3 + ["half"]
    assert all(t.get("show-number") == "none" for t in raiz.iter("tuplet") if t.get("type") == "start")


@pytest.mark.lilypond
def test_quialtera_entre_as_pautas(tmp_path):
    raiz = xml_de("\\score { \\new PianoStaff << \\new Staff = \"a\" { \\tuplet 3/2 { c'8 d' "
                  "\\change Staff = \"b\" c } \\change Staff = \"a\" c'4 c'2 } "
                  "\\new Staff = \"b\" { \\clef bass c,1 } >> \\layout { } }\n", tmp_path)
    assert sum(t == "start" and n is None for t, n in quialteras(raiz)) == 1
    notas = [n.findtext("pitch/step") for n in raiz.iter("note") if n.find("time-modification") is not None]
    assert [n for n in notas if n] == ["C", "D", "C"]
