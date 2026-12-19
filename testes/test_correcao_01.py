"""Correção 01: arquivos antigos que não convertiam."""
import xml.etree.ElementTree as ET

import pytest

from conftest import piano, xml_de
from conversor import compat


@pytest.mark.lilypond
def test_arquivo_incluido_em_sintaxe_antiga(tmp_path):
    from conversor import pipeline
    (tmp_path / "notas.ly").write_text(
        '\\version "2.10.3"\nmao = { #(set-octavation 1) c\'\'\'4 d\'\'\' #(set-octavation 0) e\'\'2 }\n',
        encoding="utf-8")
    ly = tmp_path / "peca.ly"
    ly.write_text('\\version "2.10.3"\n\\include "notas.ly"\n\\score { \\new Staff \\mao \\layout { } }\n',
                  encoding="utf-8")
    saida = tmp_path / "tmp"
    saida.mkdir()
    r = pipeline.converter_peca(ly, saida, saida / "x.musicxml")
    notas = list(ET.parse(r.gravadas[0].arquivo).getroot().iter("note"))
    assert [n.findtext("pitch/step") for n in notas] == ["C", "D", "E"]


@pytest.mark.lilypond
def test_una_corda_nao_derruba(tmp_path):
    raiz = xml_de(piano("c'2 d'", "c2\\unaCorda d\\treCorde"), tmp_path)
    assert len(list(raiz.iter("note"))) == 4


def test_revert_auto_beam_setting_sai():
    texto, regras = compat.depois_do_convert("#(revert-auto-beam-setting '(end * * * *) 3 8)\nc4")
    assert "revert-auto-beam" not in texto and "c4" in texto
    assert regras == ["revert-auto-beam-setting"]


def test_define_dentro_de_if_no_papel_sai():
    texto, regras = compat.depois_do_convert(
        "\\paper { #(if (equal? paper-width (* mm 210)) (define system-count 12)) }")
    assert "define" not in texto and texto.count("}") == 1
    assert regras == ["define dentro de if no papel"]
