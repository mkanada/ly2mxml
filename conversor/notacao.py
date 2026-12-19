"""Notação que não muda as notas tocadas (passo 18): articulações, ornamentos e metadados. O que
não se prende a uma nota (dinâmica, texto, pedal...) fica em `direcoes`.

Chamado por `montagem._montar_pauta` depois que as notas de uma pauta estão nos compassos. As
notas criadas ficam em `Montagem.refs`: `id(acorde)` → lista de `(elemento, compasso, offset)`,
um por pedaço do acorde (um acorde que atravessa a barra tem mais de um).
"""
from music21 import articulations, expressions, metadata

# Articulações do LilyPond (`articulation-type`) → classes do music21.
ARTICULACOES = {
    "staccato": articulations.Staccato,
    "staccatissimo": articulations.Staccatissimo,
    "accent": articulations.Accent,
    "tenuto": articulations.Tenuto,
    "marcato": articulations.StrongAccent,
    "stopped": articulations.Stopped,
    "snappizzicato": articulations.SnapPizzicato,
    "upbow": articulations.UpBow,
    "downbow": articulations.DownBow,
    "open": articulations.OpenString,
}
# Ornamentos: vão em `expressions` da nota.
ORNAMENTOS = {
    "fermata": expressions.Fermata,
    "trill": expressions.Trill,
    "mordent": expressions.Mordent,
    "prall": expressions.InvertedMordent,
    "upprall": expressions.InvertedMordent,
    "downprall": expressions.InvertedMordent,
    "prallup": expressions.InvertedMordent,
    "pralldown": expressions.InvertedMordent,
    "lineprall": expressions.InvertedMordent,
    "prallprall": expressions.InvertedMordent,
    "upmordent": expressions.Mordent,
    "downmordent": expressions.Mordent,
    "prallmordent": expressions.Mordent,
    "turn": expressions.Turn,
    "reverseturn": expressions.InvertedTurn,
    "arpeggio": expressions.ArpeggioMark,
}
# `\portato` é um tenuto com staccato.
COMPOSTAS = {"portato": (articulations.Tenuto, articulations.Staccato)}

DINAMICAS = {"pppppp", "ppppp", "pppp", "ppp", "pp", "p", "mp", "mf", "f", "ff", "fff", "ffff",
             "fffff", "ffffff", "fp", "sf", "sfp", "sfpp", "sfz", "sffz", "rfz", "rf", "fz", "sp",
             "spp", "pf", "n"}


# ---------------------------------------------------------------------------
# Em cada acorde: articulações e ornamentos
# ---------------------------------------------------------------------------

def aplicar(m, acordes):
    """Põe as articulações e os ornamentos de cada acorde na primeira nota escrita dele."""
    for a in acordes:
        refs = m.refs.get(id(a))
        if not refs:
            continue
        elem = refs[0][0]
        for nome in a.art:
            if nome in ARTICULACOES:
                elem.articulations.append(ARTICULACOES[nome]())
            elif nome in COMPOSTAS:
                for cls in COMPOSTAS[nome]:
                    elem.articulations.append(cls())
            elif nome in ORNAMENTOS:
                orn = ORNAMENTOS[nome]()
                if nome == "fermata":
                    orn.type = "upright"       # o padrão do music21 é a fermata de ponta-cabeça
                elem.expressions.append(orn)
            else:
                m.avisar_uma_vez(f"articulação {nome} ignorada")


# ---------------------------------------------------------------------------
# Metadados
# ---------------------------------------------------------------------------

def preencher_metadados(ps, md: metadata.Metadata):
    """Título, compositor e afins a partir do `\\header` (com os campos do Mutopia como
    reserva). A licença do Mutopia vai em `copyright`: o acervo pede atribuição."""
    campos = ps.metadados
    if not campos:
        return

    def primeiro(*nomes):
        return next((campos[n] for n in nomes if campos.get(n)), None)

    titulo = primeiro("title", "mutopiatitle")
    if titulo:
        md.title = titulo
    compositor = primeiro("composer", "mutopiacomposer")
    if compositor:
        md.composer = compositor
    opus = primeiro("opus", "mutopiaopus")
    if opus:
        md.addCustom("opus", opus)
    peca = primeiro("piece", "subtitle")
    if peca:
        md.movementName = peca
    direitos = primeiro("copyright", "license", "mutopialicense")
    if direitos:
        md.copyright = direitos
