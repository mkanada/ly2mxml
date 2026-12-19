"""Correção 13: pedal e linha de oitava."""
import pytest

from conftest import piano, xml_de


def pedais(raiz):
    return [(p.get("type"), p.get("line")) for p in raiz.iter("pedal")]


@pytest.mark.lilypond
def test_troca_de_pedal(tmp_path):
    raiz = xml_de(piano("c'1 | c'1", "c2\\sustainOn d\\sustainOff\\sustainOn | c1\\sustainOff"), tmp_path)
    assert pedais(raiz) == [("start", "no"), ("stop", "no"), ("start", "no"), ("stop", "no")]


@pytest.mark.lilypond
def test_pedal_em_colchete(tmp_path):
    raiz = xml_de(piano("c'1 | c'1", "\\set Staff.pedalSustainStyle = #'bracket "
                        "c1\\sustainOn | c1\\sustainOff"), tmp_path)
    assert pedais(raiz) == [("start", "yes"), ("stop", "yes")]


@pytest.mark.lilypond
def test_pedal_no_contexto_dynamics(tmp_path):
    raiz = xml_de(piano("c'1", "c1", "\\new Dynamics { s4\\sustainOn s2 s4\\sustainOff }"), tmp_path)
    assert pedais(raiz) == [("start", "no"), ("stop", "no")]


@pytest.mark.lilypond
def test_una_corda_vira_texto(tmp_path):
    raiz = xml_de(piano("c'2 d'", "c2\\unaCorda d\\treCorde"), tmp_path)
    assert [w.text for w in raiz.iter("words")] == ["una corda", "tre corde"]


@pytest.mark.lilypond
def test_oitava_termina_depois_da_ultima_nota(tmp_path):
    raiz = xml_de(piano("\\ottava #1 c'''4 d''' \\ottava #0 e''2", "\\ottava #-1 c,1"), tmp_path)
    filhos = [e.findtext("pitch/step") if e.tag == "note" else x.get("type")
              for e in raiz.find(".//measure") if e.tag == "note" or e.tag == "direction"
              for x in [e.find(".//octave-shift")]]
    assert filhos == ["down", "C", "D", "stop", "E", "up", "C", "stop"]
