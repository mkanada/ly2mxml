"""Correção 12: ligaduras de expressão e de frase."""
import pytest

from conftest import piano, xml_de


def ligaduras(raiz):
    """`[(nota do começo, nota do fim)]`, pareadas pelo número, como o leitor faz."""
    abertas, pares = {}, []
    for n in raiz.iter("note"):
        for s in n.iter("slur"):
            if s.get("type") == "stop":
                pares.append((abertas.pop(s.get("number")), n.findtext("pitch/step")))
            else:
                assert s.get("number") not in abertas
                abertas[s.get("number")] = n.findtext("pitch/step")
    assert not abertas
    return sorted(pares)


@pytest.mark.lilypond
def test_frase_com_ligaduras_dentro(tmp_path):
    raiz = xml_de(piano("c'8\\( d'( e') f'( g') a' b'4\\)", "c4( d e f)"), tmp_path)
    assert ligaduras(raiz) == [("C", "B"), ("C", "F"), ("D", "E"), ("F", "G")]


@pytest.mark.lilypond
def test_uma_termina_onde_a_outra_comeca(tmp_path):
    raiz = xml_de(piano("c'4( d')( e') f'", "c1"), tmp_path)
    assert ligaduras(raiz) == [("C", "D"), ("D", "E")]


@pytest.mark.lilypond
def test_ligadura_que_termina_numa_pausa(tmp_path):
    raiz = xml_de(piano("c'4( d' e' r)", "c1"), tmp_path)
    assert ligaduras(raiz) == [("C", "E")]


@pytest.mark.lilypond
def test_apojatura_ligada(tmp_path):
    raiz = xml_de(piano("\\appoggiatura d'8 c'2 e'", "c1"), tmp_path)
    assert ligaduras(raiz) == [("D", "C")]


@pytest.mark.lilypond
def test_ligadura_escondida_nao_sai(tmp_path):
    raiz = xml_de(piano("\\omit Slur c'4( d') e'2", "c1"), tmp_path)
    assert ligaduras(raiz) == []
