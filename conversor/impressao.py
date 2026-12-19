"""Ajustes no MusicXML pronto, para ele dizer o que o LilyPond imprimiu.

O music21 monta notas, vozes e compassos; o que depende do desenho (acidente, haste, barras de
colcheia, trêmulo, armadura por pauta, número de ligadura) é posto aqui, direto na árvore do XML.
Cada `<note>` sai da montagem com `id="nN"`, em que N é o número da nota na captura; a
continuação de uma nota partida na barra sai com `id="nN.K"`.
"""
import re

# Ordem dos filhos de `<note>` no MusicXML 4.0.
ORDEM_NOTA = ["grace", "cue", "chord", "pitch", "unpitched", "rest", "duration", "tie", "instrument",
              "footnote", "level", "voice", "type", "dot", "accidental", "time-modification", "stem",
              "notehead", "notehead-text", "staff", "beam", "notations", "lyric", "play"]
ACIDENTES = {-4: "flat-flat", -3: "three-quarters-flat", -2: "flat", -1: "quarter-flat", 0: "natural",
             1: "quarter-sharp", 2: "sharp", 3: "three-quarters-sharp", 4: "double-sharp"}


def _novo(pai, tag, texto=None, **atributos):
    """Cria `<tag>` em `pai` (uma `<note>`) no lugar que a ordem do MusicXML manda."""
    el = pai.makeelement(tag, {k.replace("_", "-"): v for k, v in atributos.items()})
    el.text = texto
    posicao = ORDEM_NOTA.index(tag)
    for i, filho in enumerate(pai):
        if ORDEM_NOTA.index(filho.tag) > posicao:
            pai.insert(i, el)
            return el
    pai.append(el)
    return el


def _tirar(pai, tag):
    for el in pai.findall(tag):
        pai.remove(el)


def _cabeca_de(nota, ps):
    """`(cabeça impressa, é a primeira parte da nota)`; `(None, False)` para pausa."""
    m = re.fullmatch(r"n(\d+)(\.\d+)?", nota.get("id") or "")
    if m is None:
        return None, False
    return ps.cabecas.get(int(m.group(1))), m.group(2) is None


def acidentes(raiz, ps):
    """Só os acidentes que o LilyPond imprimiu."""
    for nota in raiz.iter("note"):
        _tirar(nota, "accidental")
        cabeca, primeira = _cabeca_de(nota, ps)
        if cabeca is None or not primeira or not cabeca.acidente:
            continue
        quartos = int(float(nota.findtext("pitch/alter") or 0) * 2)
        el = _novo(nota, "accidental", ACIDENTES[quartos])
        if cabeca.cautela:
            el.set("parentheses", "yes")
