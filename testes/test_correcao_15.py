"""Correção 15: pausas e fórmulas de compasso."""
import pytest

from conftest import piano, xml_de


def pausas(raiz, pauta="1"):
    return [(n.findtext("type"), n.find("rest").get("measure"), n.get("print-object"))
            for n in raiz.iter("note") if n.find("rest") is not None and n.findtext("staff") == pauta]


@pytest.mark.lilypond
def test_minima_pontuada_nao_e_pausa_de_compasso(tmp_path):
    raiz = xml_de(piano("\\time 3/4 r2. | R2.", "c2. | c2."), tmp_path)
    assert [(p[0], p[1]) for p in pausas(raiz)][0] == ("half", None)
    assert pausas(raiz)[1][1] == "yes"


@pytest.mark.lilypond
def test_pausas_iguais_viram_uma(tmp_path):
    raiz = xml_de(piano("c'1 | << { r4 } { r4 } >> c'2.", "c1 | c1"), tmp_path)
    assert len(pausas(raiz)) == 1


@pytest.mark.lilypond
def test_pausa_escondida(tmp_path):
    raiz = xml_de(piano("r4 \\once \\omit Rest r4 c'2", "c1"), tmp_path)
    assert [p[2] for p in pausas(raiz)] == [None, "no"]


@pytest.mark.lilypond
def test_formula_escondida(tmp_path):
    raiz = xml_de(piano("\\time 3/4 c'2. | \\once \\omit Score.TimeSignature \\omit Staff.TimeSignature "
                        "\\time 4/4 c'1", "c2. | \\omit Staff.TimeSignature c1"), tmp_path)
    assert [t.get("print-object") for t in raiz.iter("time")] == [None, "no"]
