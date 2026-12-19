"""Correção 04: hastes e barras de colcheia como impressas."""
import pytest

from conftest import xml_de


def converter(musica, tmp):
    return list(xml_de("\\score { \\new Staff { " + musica + " } \\layout { } }\n", tmp).iter("note"))


@pytest.mark.lilypond
def test_hastes(tmp_path):
    notas = converter("c'4 c''' \\stemUp c''' \\stemNeutral c' | c'1", tmp_path)
    assert [n.findtext("stem") for n in notas] == ["up", "down", "up", "up", None]


@pytest.mark.lilypond
def test_barras_escritas_a_mao(tmp_path):
    notas = converter("c'8[ d' e'] f' c'8 d' \\autoBeamOff e' f'", tmp_path)
    assert [n.findtext("beam") for n in notas] == ["begin", "continue", "end", None,
                                                   "begin", "end", None, None]


@pytest.mark.lilypond
def test_gancho_da_semicolcheia(tmp_path):
    notas = converter("c'8.[ d'16] e'4 r2", tmp_path)
    assert [[(b.get("number"), b.text) for b in n.findall("beam")] for n in notas[:2]] == [
        [("1", "begin")], [("1", "end"), ("2", "backward hook")]]
