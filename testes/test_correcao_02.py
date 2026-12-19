"""Correção 02: a captura diz como cada nota foi impressa."""
import pytest

from conftest import partitura_de


def cabecas(texto, tmp):
    ps = partitura_de("\\score { \\new Staff { " + texto + " } \\layout { } }\n", tmp)
    return [ps.cabecas[a.alturas[0].n] for v in ps.vozes.values() for a in v.acordes if a.alturas]


@pytest.mark.lilypond
def test_acidente_e_cautela(tmp_path):
    c = cabecas("cis'4 cis' c' c'?", tmp_path)
    assert [x.acidente for x in c] == [True, False, True, True]
    assert [x.cautela for x in c] == [False, False, False, True]


@pytest.mark.lilypond
def test_haste_e_feixe(tmp_path):
    c = cabecas("c'8.[ d'16] c'''4 c'1*1/2", tmp_path)
    assert [x.haste for x in c] == [1, 1, -1, 0]
    assert c[0].feixe == c[1].feixe > 0 and c[2].feixe == 0
    assert [x.barras for x in c] == [(0, 1), (2, 0), (0, 0), (0, 0)]


@pytest.mark.lilypond
def test_tremolo(tmp_path):
    c = cabecas("c'2:16 \\repeat tremolo 8 { c'32 e' }", tmp_path)
    assert [x.tremolo for x in c] == [2, 0, 0] and [x.vao > 0 for x in c] == [False, True, True]
    assert c[1].fig == 1


@pytest.mark.lilypond
def test_cada_nota_tem_o_seu_numero(tmp_path):
    ps = partitura_de("\\score { \\new Staff { <c' e' g'>4 c' } \\layout { } }\n", tmp_path)
    numeros = [h.n for v in ps.vozes.values() for a in v.acordes for h in a.alturas]
    assert sorted(numeros) == [1, 2, 3, 4] and set(ps.cabecas) == {1, 2, 3, 4}
