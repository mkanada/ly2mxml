"""Correção 11: dedilhado na nota certa."""
import pytest

from conftest import piano, xml_de


def dedos(raiz):
    return [(n.findtext("pitch/step"), [f.text for f in n.iter("fingering")]) for n in raiz.iter("note")
            if n.find("notations/technical/fingering") is not None]


@pytest.mark.lilypond
def test_dedo_dentro_do_acorde(tmp_path):
    raiz = xml_de(piano("<c'-1 e'-3 g'-5>1", "c1"), tmp_path)
    assert dedos(raiz) == [("C", ["1"]), ("E", ["3"]), ("G", ["5"])]


@pytest.mark.lilypond
def test_dois_dedos_no_acorde_inteiro(tmp_path):
    raiz = xml_de(piano("<c' e'>1-4-2", "c1"), tmp_path)
    (_, achados), = dedos(raiz)
    assert sorted(achados) == ["2", "4"]


@pytest.mark.lilypond
def test_troca_de_dedo(tmp_path):
    raiz = xml_de(piano("c'2-1-2 d'-3", "c1"), tmp_path)
    assert [(n, sorted(d)) for n, d in dedos(raiz)] == [("C", ["1", "2"]), ("D", ["3"])]
