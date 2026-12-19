"""Configuração comum dos testes: caminhos e o pulo dos testes que chamam o LilyPond."""
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
TESTES_LY = RAIZ / "testes" / "ly"
LILYPOND = RAIZ / "ferramentas" / "lilypond" / "bin" / "lilypond"

# Permite `import conversor...` sem instalar o pacote.
sys.path.insert(0, str(RAIZ))


def pytest_collection_modifyitems(config, items):
    if LILYPOND.exists():
        return
    pular = pytest.mark.skip(reason="ferramentas/lilypond não existe")
    for item in items:
        if "lilypond" in item.keywords:
            item.add_marker(pular)


def xml_de(texto, tmp):
    """Converte o `.ly` dado em `texto` e devolve a raiz do MusicXML. `tmp`: a pasta do teste."""
    from conversor import pipeline
    ly = tmp / "x.ly"
    ly.write_text('\\version "2.26.0"\n' + texto, encoding="utf-8")
    r = pipeline.converter_peca(ly, tmp, tmp / "x.musicxml")
    return ET.parse(r.gravadas[0].arquivo).getroot()


def piano(cima, baixo, extra=""):
    """Um `\\score` com duas pautas; `extra` entra entre elas (um contexto `Dynamics`, por exemplo)."""
    return (f"\\score {{ \\new PianoStaff << \\new Staff {{ {cima} }} {extra} "
            f"\\new Staff {{ \\clef bass {baixo} }} >> \\layout {{ }} }}\n")


def partitura_de(texto, tmp):
    """A partitura lida da captura, sem montar o MusicXML."""
    from conversor import eventos, lilypond
    ly = tmp / "x.ly"
    ly.write_text('\\version "2.26.0"\n' + texto, encoding="utf-8")
    return eventos.ler(lilypond.capturar(ly, tmp, sem_midi=True).eventos)[0]
