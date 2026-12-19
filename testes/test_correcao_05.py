"""Correção 05: armadura de cada pauta."""
import pytest

from conftest import piano, xml_de


def armaduras(raiz):
    """`[(compasso, number, fifths)]`."""
    return [(i, k.get("number"), k.findtext("fifths")) for i, c in enumerate(raiz.iter("measure"), 1)
            for k in c.iter("key")]


@pytest.mark.lilypond
def test_muda_numa_pauta_so(tmp_path):
    raiz = xml_de(piano("\\key g \\major c'1 | \\key d \\major c'1", "\\key g \\major c1 | c1"), tmp_path)
    assert armaduras(raiz) == [(1, None, "1"), (2, "1", "2")]


@pytest.mark.lilypond
def test_armaduras_diferentes_desde_o_comeco(tmp_path):
    raiz = xml_de(piano("\\key g \\major c'1 | \\key c \\major c'1", "\\key f \\major c1 | \\key c \\major c1"),
                  tmp_path)
    assert armaduras(raiz) == [(1, "1", "1"), (1, "2", "-1"), (2, None, "0")]


@pytest.mark.lilypond
def test_armadura_no_comeco_do_compasso(tmp_path):
    raiz = xml_de(piano("c'1 | \\key g \\major c'1", "c1 | \\key d \\major c1"), tmp_path)
    segundo = list(raiz.iter("measure"))[1]
    assert segundo[0].tag == "attributes" and len(segundo[0].findall("key")) == 2
