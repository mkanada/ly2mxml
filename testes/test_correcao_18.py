"""Correção 18: o que a prova final achou."""
import pytest

from conftest import piano, xml_de


def repeticoes(raiz):
    return [(i, r.get("direction")) for i, c in enumerate(raiz.iter("measure"), 1) for r in c.iter("repeat")]


@pytest.mark.lilypond
def test_after_grace_fica_no_compasso_da_nota(tmp_path):
    raiz = xml_de(piano("\\afterGrace c''1( { b'16 c'' } | d''1)", "c1 | c1"), tmp_path)
    compassos = [[n.findtext("pitch/step") for n in c.iter("note") if n.findtext("staff") == "1"]
                 for c in raiz.iter("measure")]
    assert compassos == [["C", "B", "C"], ["D"]]


@pytest.mark.lilypond
def test_after_grace_no_fim_da_peca_nao_se_perde(tmp_path):
    raiz = xml_de(piano("c'1 | \\afterGrace c''1 { b'16 c'' }", "c1 | c1"), tmp_path)
    assert len([n for n in raiz.iter("note") if n.find("grace") is not None]) == 2


@pytest.mark.lilypond
def test_repeat_volta_1_nao_e_repeticao(tmp_path):
    raiz = xml_de(piano("c'1 | c'2 \\repeat volta 1 { c'2 | c'1 } | c'1", "c1 | c1 | c1 | c1"), tmp_path)
    assert repeticoes(raiz) == [] and len(list(raiz.iter("measure"))) == 4


@pytest.mark.lilypond
def test_glifo_de_repeticao_com_variante(tmp_path):
    raiz = xml_de(piano("c'1 | c'2 \\bar \".|:-|\" c'2 | c'1 \\bar \":|.\"", "c1 | c1 | c1"), tmp_path)
    assert [d for _, d in repeticoes(raiz)] == ["forward", "backward"]


@pytest.mark.lilypond
def test_fermata_sobre_a_barra_final_sai_uma_vez(tmp_path):
    raiz = xml_de(piano("c'1 | d'1 \\mark \\markup { \\musicglyph \"scripts.ufermata\" } \\bar \"|.\"",
                        "c1 | c1"), tmp_path)
    assert len(list(raiz.iter("fermata"))) == 1
