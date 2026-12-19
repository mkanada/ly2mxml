"""Correção 08: dinâmicas e grampos no instante em que foram impressos."""
from fractions import Fraction as F

import pytest

from conftest import piano, xml_de


def direcoes(raiz):
    """`[(instante em semibreves, pauta, tag, texto ou tipo)]` das `<direction>` da peça."""
    achadas, inicio = [], F(0)
    for c in raiz.iter("measure"):
        div = int(raiz.findtext(".//divisions")) * 4
        cursor = maior = F(0)
        for e in c:
            if e.tag == "direction":
                for tipo in e.findall("direction-type"):
                    x = tipo[0][0] if tipo[0].tag == "dynamics" else tipo[0]
                    achadas.append((inicio + cursor, e.findtext("staff"), tipo[0].tag,
                                    x.tag if tipo[0].tag == "dynamics" else x.get("type") or x.text))
            elif e.tag in ("note", "backup", "forward") and e.find("chord") is None and e.find("grace") is None:
                d = F(int(e.findtext("duration")), div)
                cursor += -d if e.tag == "backup" else d
                maior = max(maior, cursor)
        inicio += maior
    return achadas


@pytest.mark.lilypond
def test_dinamica_na_nota(tmp_path):
    raiz = xml_de(piano("c'2\\p d'\\sfz | c'1", "c1 | c1\\ff"), tmp_path)
    assert direcoes(raiz) == [(F(0), "1", "dynamics", "p"), (F(1, 2), "1", "dynamics", "sfz"),
                              (F(1), "2", "dynamics", "ff")]


@pytest.mark.lilypond
def test_dinamica_onde_nao_ha_nota(tmp_path):
    raiz = xml_de(piano("c'1", "c1", "\\new Dynamics { s4\\p s4 s4\\f s4 }"), tmp_path)
    assert sorted(direcoes(raiz)) == [(F(0), "1", "dynamics", "p"), (F(1, 2), "1", "dynamics", "f")]


@pytest.mark.lilypond
def test_grampo_termina_no_meio_da_nota(tmp_path):
    raiz = xml_de(piano("c'1", "c1", "\\new Dynamics { s4 s4\\< s4\\! s4\\p }"), tmp_path)
    assert sorted(direcoes(raiz)) == [(F(1, 4), "1", "wedge", "crescendo"), (F(1, 2), "1", "wedge", "stop"),
                                      (F(3, 4), "1", "dynamics", "p")]


@pytest.mark.lilypond
def test_cresc_por_extenso(tmp_path):
    raiz = xml_de(piano("\\crescTextCresc c'4\\< d' e' f'\\!", "c1"), tmp_path)
    assert direcoes(raiz) == [(F(0), "1", "words", "cresc.")]
