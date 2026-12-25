"""Correções de sintaxe antiga que o convert-ly não faz (conversor/compat.py)."""
import pytest

from conftest import RAIZ
from conversor import compat


def depois(texto):
    return compat.depois_do_convert(texto)


def test_set_octavation_vira_ottava():
    texto, regras = depois("OCTAVEEND = #(set-octavation 0)\nB = { #(set-octavation -1) c'4 }")
    assert "\\ottava #0" in texto and "\\ottava #-1" in texto and "set-octavation" not in texto
    assert regras == ["set-octavation (×2)"]


def test_override_auto_beam_setting_sai():
    texto, regras = depois("  #(override-auto-beam-setting '(end * * * *) 6 8 'Score)\n  c4")
    assert "override-auto-beam" not in texto and texto.count("\n") == 1
    assert regras == ["override-auto-beam-setting"]


def test_apply_music_unfold_repeats():
    texto, _ = depois("\\applyMusic #unfold-repeats \\primoUp")
    assert texto == "\\unfoldRepeats \\primoUp"


@pytest.mark.parametrize("antigo,novo", [
    ("f8'-5_\\p ( d", "f'8-5_\\p ( d"),
    ("cis16,, d", "cis,,16 d"),
    ("a4.' b", "a'4. b"),
])
def test_marcas_de_oitava_antes_da_duracao(antigo, novo):
    texto, regras = depois(antigo)
    assert texto == novo and regras


@pytest.mark.parametrize("intacto", [
    "c'8 d'", "\\relative c' { c4 }", "c4 \"nota8'\"", "\\key c \\major",
    "fis'8 gis'", "r8 s4",
])
def test_nao_mexe_no_que_esta_certo(intacto):
    texto, regras = depois(intacto)
    assert texto == intacto and regras == []


def test_old_relative_comentado_sai_antes_do_convert():
    texto, regras = compat.antes_do_convert("%% #(ly:set-option 'old-relative)\n\\version \"2.16.1\"")
    assert "old-relative" not in texto and regras == ["old-relative comentado"]
    # Sem comentário, a opção muda o significado das notas: fica como está (o convert-ly falha).
    texto, regras = compat.antes_do_convert("#(ly:set-option 'old-relative)")
    assert "old-relative" in texto and regras == []


def test_preserva_as_linhas():
    original = "a\n#(set-octavation 1)\n#(override-auto-beam-setting 'x)\nb\n"
    texto, _ = depois(original)
    assert texto.count("\n") == original.count("\n")


@pytest.mark.parametrize("duracao,momento", [
    ("4", "1/4"), ("4.", "3/8"), ("2..", "7/8"), ("1", "1"), ("1*5/8", "5/8"), ("8*10", "5/4"),
])
def test_music_length_do_convert_volta_a_scheme(duracao, momento):
    texto, regras = compat.restaurar_momentos(
        "", f"\\set Score.measurePosition = \\musicLength {duracao} d[ c]")
    assert texto == f"\\set Score.measurePosition = #(ly:make-moment {momento}) d[ c]"
    assert regras == ["musicLength do convert-ly"]


def test_music_length_escrito_pelo_autor_fica():
    original = "\\set Score.measurePosition = \\musicLength 4 d[ c]"
    assert compat.restaurar_momentos(original, original) == (original, [])


@pytest.mark.lilypond
@pytest.mark.parametrize("versao", ["2.12.0", "2.16.1", "2.18.2"])
def test_duracao_corrente_sobrevive_ao_make_moment(tmp_path, versao):
    """As colcheias depois do `measurePosition` seguem colcheias."""
    import xml.etree.ElementTree as ET
    from conversor import pipeline
    ly = tmp_path / "x.ly"
    ly.write_text(f'\\version "{versao}"\n' + "\\score { \\relative c' { \\time 4/4 c8 d e f "
                  "\\set Score.measurePosition = #(ly:make-moment 2 4) g a b c } \\layout { } }\n",
                  encoding="utf-8")
    r = pipeline.converter_peca(ly, tmp_path, tmp_path / "x.musicxml")
    raiz = ET.parse(r.gravadas[0].arquivo).getroot()
    assert [n.findtext("type") for n in raiz.iter("note") if n.find("pitch") is not None] == ["eighth"] * 8
