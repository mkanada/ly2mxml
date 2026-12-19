"""Correção 10: articulações, ornamentos e fermatas."""
import pytest

from conftest import piano, xml_de


def com(raiz, sinal):
    """Os nomes das notas que levam o sinal (`R`: pausa)."""
    return [n.findtext("pitch/step") or "R" for n in raiz.iter("note") if n.find(f"notations//{sinal}") is not None]


@pytest.mark.lilypond
def test_sinal_dentro_do_acorde(tmp_path):
    raiz = xml_de(piano("<c'-. e'>2 <c' g'-> >2", "c1"), tmp_path)
    assert len(com(raiz, "staccato")) == 1 and len(com(raiz, "accent")) == 1


@pytest.mark.lilypond
def test_fermata_em_pausa(tmp_path):
    raiz = xml_de(piano("c'2 r2\\fermata | R1\\fermata", "c1 | c1"), tmp_path)
    assert com(raiz, "fermata") == ["R", "R"]


@pytest.mark.lilypond
def test_sinal_no_instante_exato(tmp_path):
    raiz = xml_de(piano("<< { c''4 d'' e'' f'' } \\\\ { s4 s-> s s } >>", "c1"), tmp_path)
    assert com(raiz, "accent") == ["D"]


@pytest.mark.lilypond
def test_glifo_escrito_como_texto(tmp_path):
    raiz = xml_de(piano("c'4 d'^\\markup { \\musicglyph \"scripts.turn\" } e' f'", "c1"), tmp_path)
    assert com(raiz, "turn") == ["D"] and not list(raiz.iter("words"))


@pytest.mark.lilypond
def test_trinado_com_linha(tmp_path):
    raiz = xml_de(piano("c''2\\startTrillSpan d''4\\stopTrillSpan e''", "c1"), tmp_path)
    assert com(raiz, "trill-mark") == ["C"]
    assert [w.get("type") for w in raiz.iter("wavy-line")] == ["start", "stop"]


@pytest.mark.lilypond
def test_sinal_no_contexto_dynamics(tmp_path):
    raiz = xml_de(piano("c'2 d'", "c1", "\\new Dynamics \\with { \\consists \"Script_engraver\" } { s2 s2\\fermata }"), tmp_path)
    assert com(raiz, "fermata") == ["D"]
