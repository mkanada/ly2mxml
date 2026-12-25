"""Correção 19: peças do Mutopia que o acervo novo trouxe e não convertiam."""
import shutil
from fractions import Fraction as F

import pytest

from conftest import piano, xml_de
from conversor import compat, comparacao


def notas(raiz):
    return [n for n in raiz.iter("note") if n.find("pitch") is not None]


def compasso_e_formulas(raiz):
    parte = raiz.find("part")
    formulas = [f"{t.findtext('beats')}/{t.findtext('beat-type')}" for t in parte.iter("time")]
    return len(parte.findall("measure")), formulas


def conferir(texto, tmp):
    """Converte `texto` (com `\\version`) e devolve `(resultado, comparações com o MIDI)`."""
    from conversor import pipeline
    ly = tmp / "x.ly"
    ly.write_text('\\version "2.26.0"\n' + texto, encoding="utf-8")
    r = pipeline.converter_peca(ly, tmp, tmp / "x.musicxml", sem_midi=False)
    return r, comparacao.comparar_resultado("x", r)


def test_socorro_fecha_o_papel_que_ficou_aberto():
    texto, regras = compat.socorro("{ c'1 }\n\\paper {\n  indent = 0 % }\n")
    assert regras and texto.rstrip().endswith("}")
    assert texto.count("{") - texto.count("}") <= 1        # a `}` do comentário não conta


def test_socorro_troca_a_tagline_com_markup():
    texto, regras = compat.socorro('\\header { tagline = \\markup { \\line { \\quem "}" } } }\n')
    assert regras and "tagline = ##f }" in texto and "\\quem" not in texto


def test_socorro_nao_mexe_no_que_esta_certo():
    texto = "\\header { title = \"x\" }\n\\paper { indent = 0 }\n{ c'1 }\n"
    assert compat.socorro(texto) == (texto, [])


def test_apojatura_nao_toma_a_nota_de_outra_voz():
    def nota(midi, ini, dur, voz):
        return {"midi": midi, "ini": ini, "dur": dur, "voz": voz, "c": 1, "continuacoes": []}
    principais = [nota(60, F(0), F(1, 2), 1), nota(64, F(15, 32), F(1, 64), 2),
                  nota(62, F(1, 2), F(1, 2), 1)]
    apojatura = {"midi": 64, "ini": F(1, 2), "g": F(-1, 64), "voz": 1, "c": 1, "lig": False}
    midi = [(0, 60, 768), (720, 64, 24), (744, 64, 24), (768, 62, 768)]
    r = comparacao.comparar_partitura(principais, [apojatura], (midi, 1536))
    assert r["ok"], r["diferencas"]


@pytest.mark.lilypond
def test_papel_aberto_e_tagline_quebrada_convertem(tmp_path):
    raiz = xml_de(piano("c''1", "c1")
                  + "\\header { tagline = \\markup { \\semDono } }\n\\paper {\n", tmp_path)
    assert len(notas(raiz)) == 2


@pytest.mark.lilypond
def test_sem_version_vale_a_do_arquivo_incluido(tmp_path):
    from conversor import pipeline
    (tmp_path / "comum.ily").write_text('\\version "2.11.9"\n', encoding="utf-8")
    ly = tmp_path / "x.ly"
    ly.write_text('\\include "comum.ily"\n'
                  "\\score { \\new Staff { \\compressMusic #'(2 . 3) { c''8 d'' e'' } r4 r2 } "
                  "\\layout { } }\n", encoding="utf-8")
    r = pipeline.converter_peca(ly, tmp_path, tmp_path / "x.musicxml")
    assert any("sem \\version: convertido como 2.11.9" in a for a in r.avisos)


@pytest.mark.lilypond
def test_include_com_maiusculas_trocadas(tmp_path):
    (tmp_path / "Notas.ily").write_text('\\version "2.26.0"\nalto = { c\'\'1 }\n', encoding="utf-8")
    raiz = xml_de('\\include "notas.ily"\n' + piano("\\alto", "c1"), tmp_path)
    assert len(notas(raiz)) == 2


@pytest.mark.lilypond
def test_pauta_vazia_criada_sem_querer_nao_entra(tmp_path):
    # O `\\time` antes do `<<` faz o LilyPond criar uma terceira pauta, só com a fórmula.
    raiz = xml_de("\\score { \\new PianoStaff { \\time 3/8 \\tempo 8 = 60 << "
                  "\\context Staff = \"RH\" { c''4. } "
                  "\\context Staff = \"LH\" { \\clef bass c4. } >> } \\layout { } }\n", tmp_path)
    assert max(int(s.text) for s in raiz.iter("staves")) == 2


@pytest.mark.lilypond
def test_compassos_contados_por_pauta_na_polimetria(tmp_path):
    # O `Score` não conta o tempo; a pauta de cima escreve 18/16 num compasso que dura 3/4.
    tres = ("\\scaleDurations #'(4 . 6) { \\time 18/16 \\set Timing.measureLength = #3/4 "
            "\\repeat unfold 36 c''16 }")
    raiz = xml_de(f"\\score {{ \\new PianoStaff << \\new Staff {{ {tres} }} "
                  "\\new Staff { \\clef bass \\time 3/4 c2. c2. } >> "
                  "\\layout { \\context { \\Score \\remove \"Timing_translator\" } "
                  "\\context { \\Staff \\consists \"Timing_translator\" } } }\n", tmp_path)
    assert compasso_e_formulas(raiz) == (2, ["3/4"])


@pytest.mark.lilypond
def test_midi_que_volta_no_tempo_usa_gabarito_sem_apojaturas(tmp_path):
    r, comparadas = conferir(
        "\\score { \\new Staff << { c''2 \\appoggiatura d''8 c''2 | c''1 } \\\\ "
        "{ c'4. c'16 d'32 e'64 f'64 f'2 | g'4 a' b' c' } >> \\layout { } }\n", tmp_path)
    assert "Going back in MIDI time" in r.captura.log      # o defeito do LilyPond continua lá
    assert all(c["ok"] for c in comparadas), [c["linhas"] for c in comparadas]
    assert any("apojaturas não conferidas" in a for a in r.gravadas[0].avisos)


@pytest.mark.lilypond
def test_ligadura_fica_na_voz_quando_o_acorde_se_divide(tmp_path):
    raiz = xml_de("\\score { \\new Staff { \\new Voice { "
                  "<< { b16 d'16 ~ d'8 } { s8 a'16 gis'16 } >> r4 r2 } } \\layout { } }\n", tmp_path)
    res = [(n.findtext("voice"), [t.get("type") for t in n.findall("tie")])
           for n in notas(raiz) if n.findtext("pitch/step") == "D"]
    assert [t for _, t in res] == [["start"], ["stop"]] and res[0][0] == res[1][0]
