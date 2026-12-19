"""Correção 07: a captura diz quais símbolos foram impressos, e onde."""
from fractions import Fraction as F

import pytest

from conftest import partitura_de, piano


def simbolos(texto, tmp, *nomes):
    return [s for s in partitura_de(texto, tmp).simbolos if s.nome in nomes]


@pytest.mark.lilypond
def test_dinamica_e_grampo(tmp_path):
    achados = simbolos(piano("c'4\\p d'\\< e' f'\\! | c'1", "c1 | c1"), tmp_path, "DynamicText", "Hairpin")
    p, grampo = sorted(achados, key=lambda s: s.t)
    assert (p.nome, p.texto, p.t, p.pauta) == ("DynamicText", "p", F(0), 1)
    assert (grampo.cresce, grampo.t, grampo.fim) == (1, F(1, 4), F(3, 4))


@pytest.mark.lilypond
def test_contexto_dynamics_fica_fora_das_pautas(tmp_path):
    s, = simbolos(piano("c'1", "c1", "\\new Dynamics { s2 s2\\f }"), tmp_path, "DynamicText")
    assert (s.texto, s.t, s.pauta) == ("f", F(1, 2), 0)


@pytest.mark.lilypond
def test_o_que_foi_escondido_nao_sai(tmp_path):
    musica = ("\\once \\omit DynamicText c'2\\f \\once \\hide TextScript d'^\"a\" | "
              "\\once \\override Score.MetronomeMark.stencil = ##f \\tempo 4 = 90 c'1")
    assert not simbolos(piano(musica, "c1 | c1"), tmp_path, "DynamicText", "TextScript", "MetronomeMark")


@pytest.mark.lilypond
def test_das_pausas_so_saem_as_escondidas(tmp_path):
    s, = simbolos(piano("r2 \\once \\omit Rest r2", "c1"), tmp_path, "Rest")
    assert s.t == F(1, 2)


@pytest.mark.lilypond
def test_numero_da_quialtera_e_andamento(tmp_path):
    texto = piano("\\tempo \"Lento\" 4. = 60 \\tuplet 3/2 { c'8 d' e' } c'4 c'2", "c1")
    ps = partitura_de(texto, tmp_path)
    por_nome = {s.nome: s for s in ps.simbolos}
    assert por_nome["TupletNumber"].numero == 3
    marca = por_nome["MetronomeMark"]
    assert marca.texto.startswith("Lento") and marca.bpm == 60 and marca.unidade == {"fig": 2, "pontos": 1}
