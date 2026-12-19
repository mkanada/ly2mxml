"""Correção 16: repetição escrita à mão e ordem das vozes."""
import pytest

from conftest import piano, xml_de


@pytest.mark.lilypond
def test_repeticao_desenhada_com_bar(tmp_path):
    raiz = xml_de(piano("c'1 \\bar \".|:\" c'1 | d'1 \\bar \":|.\" e'1", "c1 c1 c1 c1"), tmp_path)
    repeticoes = [(i, r.get("direction")) for i, c in enumerate(raiz.iter("measure"), 1)
                  for r in c.iter("repeat")]
    assert repeticoes == [(2, "forward"), (3, "backward")]


@pytest.mark.lilypond
def test_voz_de_cima_vem_primeiro(tmp_path):
    raiz = xml_de(piano("<< \\new Voice { \\voiceTwo c'1*1/2 c'2 } \\new Voice { \\voiceOne e''4 r e'' r } >>",
                        "c1"), tmp_path)
    voz = {n.findtext("pitch/step"): n.findtext("voice") for n in raiz.iter("note")
           if n.findtext("staff") == "1" and n.find("pitch") is not None}
    assert voz == {"E": "1", "C": "2"}
