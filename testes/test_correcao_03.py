"""Correção 03: só os acidentes que o LilyPond imprimiu."""
import pytest

from conftest import piano, xml_de


def acidentes(raiz):
    return [n.findtext("accidental") for n in raiz.iter("note") if n.find("pitch") is not None]


@pytest.mark.lilypond
def test_acidente_so_onde_foi_impresso(tmp_path):
    raiz = xml_de("\\score { \\new Staff { \\key g \\major fis'4 f' f' fis' | fis'1 } \\layout { } }\n",
                  tmp_path)
    assert acidentes(raiz) == [None, "natural", None, "sharp", None]


@pytest.mark.lilypond
def test_acidente_de_cautela_entre_parenteses(tmp_path):
    raiz = xml_de("\\score { \\new Staff { cis'2 cis'? | c'1 } \\layout { } }\n", tmp_path)
    assert acidentes(raiz) == ["sharp", "sharp", None]
    assert [a.get("parentheses") for a in raiz.iter("accidental")] == [None, "yes"]


@pytest.mark.lilypond
def test_nota_ligada_na_outra_linha_nao_repete_o_acidente(tmp_path):
    raiz = xml_de(piano("cis'1~ | cis'1", "c1 | c1"), tmp_path)
    assert acidentes(raiz).count("sharp") == 1


@pytest.mark.lilypond
def test_quialtera_de_13_nao_arredonda(tmp_path):
    raiz = xml_de("\\score { \\new Staff { \\tuplet 13/8 { \\repeat unfold 13 c'32 } c'4 r2 } "
                  "\\layout { } }\n", tmp_path)
    divisoes = int(raiz.findtext(".//divisions"))
    duracoes = [int(d.text) for d in raiz.iter("duration")]
    assert divisoes % 13 == 0 and sum(duracoes) == 4 * divisoes
