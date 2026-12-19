"""Correção 06: trêmulos."""
import pytest

from conftest import xml_de


def tremolos(musica, tmp):
    raiz = xml_de("\\score { \\new Staff { " + musica + " } \\layout { } }\n", tmp)
    return raiz, [(t.get("type"), t.text) for t in raiz.iter("tremolo")]


@pytest.mark.lilypond
def test_tracos_na_haste(tmp_path):
    _, achados = tremolos("c'2:16 <c' e'>4:8 c'4", tmp_path)
    assert achados == [("single", "2"), ("single", "1")]


@pytest.mark.lilypond
def test_tremolo_entre_duas_notas(tmp_path):
    raiz, achados = tremolos("\\repeat tremolo 8 { c'32 e' } c'2", tmp_path)
    assert achados == [("start", "3"), ("stop", "3")]
    notas = list(raiz.iter("note"))[:2]
    assert [n.findtext("type") for n in notas] == ["half", "half"]
    assert [n.findtext("time-modification/actual-notes") for n in notas] == ["2", "2"]
    assert notas[0].findtext("duration") == str(int(raiz.findtext(".//divisions")))


@pytest.mark.lilypond
def test_tremolo_entre_acordes(tmp_path):
    _, achados = tremolos("\\repeat tremolo 8 { <c' g'>16 <e' c''> }", tmp_path)
    assert achados == [("start", "2"), ("stop", "2")]
