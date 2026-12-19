"""Dinâmicas, textos, andamentos e saltos, postos no MusicXML pronto.

Cada símbolo impresso pelo LilyPond (linha `simbolo` da captura) vira uma `<direction>` no instante
exato dele, mesmo quando não há nota ali (um `s4\\f` ou um contexto `\\new Dynamics`).
"""
import re
from bisect import bisect_right
from fractions import Fraction

from .notacao import DINAMICAS

# Glifo escrito como texto (`\\markup { \\musicglyph "scripts.segno" }`): vira <direction>.
MARCAS = {"scripts.segno": "segno", "scripts.coda": "coda"}
GLIFO = re.compile(r"\b(?:scripts|accidentals|noteheads|rests|flags|clefs|dots|pedal|timesig)\.[\w.]+")
TEXTOS = {"DynamicText", "DynamicTextSpanner", "TextScript", "MetronomeMark", "TextMark", "RehearsalMark",
          "SectionLabel", "JumpScript", "SostenutoPedal", "UnaCordaPedal", "MultiMeasureRestText"}
UNIDADES = {0: "whole", 1: "half", 2: "quarter", 3: "eighth", 4: "16th", 5: "32nd"}


def _el(pai, tag, texto=None, **atributos):
    el = pai.makeelement(tag, {k.replace("_", "-"): v for k, v in atributos.items()})
    el.text = texto
    pai.append(el)
    return el


class Lugar:
    """Onde cada instante da peça fica no XML."""

    def __init__(self, raiz, medidas):
        self.parte = next(raiz.iter("part"))
        self.compassos = self.parte.findall("measure")
        self.medidas = medidas
        self.inicios = [md.t0 for md in medidas]
        self.divisoes = int(next(raiz.iter("divisions")).text) * 4      # por semibreve

    def indice(self, t, fim=False):
        """O compasso que contém `t`. Com `fim`, a barra pertence ao compasso que termina nela."""
        i = max(0, bisect_right(self.inicios, t) - 1)
        return i - 1 if fim and i > 0 and self.inicios[i] == t else i

    def notas(self, indice):
        """`(instante, elemento)` das notas e pausas do compasso; a do acorde, só a primeira."""
        cursor = Fraction(0)
        for e in self.compassos[indice]:
            if e.tag in ("backup", "forward"):
                d = Fraction(int(e.findtext("duration")), self.divisoes)
                cursor += d if e.tag == "forward" else -d
            elif e.tag == "note" and e.find("chord") is None:
                yield self.inicios[indice] + cursor, e
                if e.find("grace") is None:
                    cursor += Fraction(int(e.findtext("duration")), self.divisoes)

    def inserir(self, t, pauta, direcao, fim=False):
        """Põe a `<direction>` antes da primeira nota da pauta em `t`; sem nota ali, no fim do
        compasso, com `<backup>`."""
        i = self.indice(t, fim)
        compasso = self.compassos[i]
        _el(direcao, "staff", str(pauta))
        for instante, nota in self.notas(i):
            if instante == t and nota.findtext("staff", "1") == str(pauta):
                compasso.insert(list(compasso).index(nota), direcao)
                return
        # Sem nota em `t`: no fim do compasso, com o cursor levado até `t` e trazido de volta. Não dá
        # para usar `<offset>`: o Verovio o ignora nos grampos e nos textos.
        cursor = Fraction(0)
        for e in compasso:
            if e.tag in ("backup", "forward") or e.tag == "note" and e.find("chord") is None \
                    and e.find("grace") is None:
                d = Fraction(int(e.findtext("duration")), self.divisoes)
                cursor += -d if e.tag == "backup" else d
        fim_do_compasso = len(compasso)
        while fim_do_compasso and compasso[fim_do_compasso - 1].tag == "barline":
            fim_do_compasso -= 1
        novos, passo = [direcao], int((t - self.inicios[i] - cursor) * self.divisoes)
        if passo:
            novos = [self._mover(passo), direcao, self._mover(-passo)]
        for k, el in enumerate(novos):
            compasso.insert(fim_do_compasso + k, el)

    def _mover(self, passo):
        """`<forward>` ou `<backup>` de `passo` divisões."""
        el = self.parte.makeelement("forward" if passo > 0 else "backup", {})
        _el(el, "duration", str(abs(passo)))
        return el

    def ultima(self, t, pauta):
        """O instante da última nota ou pausa da pauta no compasso que termina em `t`."""
        i = self.indice(t, True)
        return max((q for q, nota in self.notas(i) if nota.findtext("staff", "1") == str(pauta)),
                   default=self.inicios[i])


def _direcao(lugar, lado):
    return lugar.parte.makeelement("direction", {"placement": lado})


def aplicar(raiz, ps, medidas, pauta_xml):
    """`pauta_xml`: número da pauta na captura → `<staff>` (as que não saem no XML não estão nele)."""
    if not ps.simbolos:
        return
    lugar = Lugar(raiz, medidas)
    abertos = {}                        # número do wedge -> instante em que termina
    for s in sorted(ps.simbolos, key=lambda s: s.t):
        if s.pauta and s.pauta not in pauta_xml:
            continue
        pauta = pauta_xml.get(s.pauta, 1)
        if s.nome == "Hairpin":
            _grampo(lugar, s, pauta, abertos, ps.fim)
        elif s.nome in ("SegnoMark", "CodaMark"):
            d = _direcao(lugar, "above")
            _el(_el(d, "direction-type"), "segno" if s.nome == "SegnoMark" else "coda")
            lugar.inserir(s.t, pauta, d)
        elif s.nome in TEXTOS:
            _texto(lugar, s, pauta)


def _texto(lugar, s, pauta):
    texto = s.texto
    for glifo in GLIFO.findall(texto):
        if glifo in MARCAS:
            d = _direcao(lugar, "above")
            _el(_el(d, "direction-type"), MARCAS[glifo])
            no_fim = s.t >= lugar.medidas[-1].t1
            lugar.inserir(lugar.ultima(s.t, pauta) if no_fim else s.t, pauta, d)
    texto = " ".join(GLIFO.sub(" ", texto).split())
    dinamica = s.nome in ("DynamicText", "DynamicTextSpanner")
    embaixo = dinamica or s.nome in ("TextScript", "MultiMeasureRestText")
    lado = {1: "above", -1: "below"}.get(s.lado, "below" if embaixo else "above")
    d = _direcao(lugar, lado)
    if s.nome == "DynamicText" and texto in DINAMICAS:
        _el(_el(_el(d, "direction-type"), "dynamics"), texto)
    elif texto:
        _el(_el(d, "direction-type"), "words", texto,
            **({"font_style": "italic"} if dinamica else {}),
            **({"font_weight": "bold"} if s.nome == "MetronomeMark" else {}))
    if s.nome == "MetronomeMark" and s.bpm is not None and s.unidade:
        m = _el(_el(d, "direction-type"), "metronome")
        _el(m, "beat-unit", UNIDADES.get(s.unidade["fig"], "quarter"))
        for _ in range(s.unidade["pontos"]):
            _el(m, "beat-unit-dot")
        _el(m, "per-minute", str(s.bpm[0] if isinstance(s.bpm, list) else s.bpm))
    if len(d):
        # "D.C. al Fine" fica na última nota do compasso que termina ali: no instante da barra, o
        # leitor o desenharia depois dela.
        no_fim = s.nome == "JumpScript" or s.t >= lugar.medidas[-1].t1
        lugar.inserir(lugar.ultima(s.t, pauta) if no_fim else s.t, pauta, d)


def _grampo(lugar, s, pauta, abertos, fim_da_peca):
    fim = s.fim if s.fim is not None else fim_da_peca
    if fim <= s.t:
        return
    numero = next(n for n in range(1, 99) if abertos.get(n, 0) <= s.t)
    abertos[numero] = fim
    for t, tipo in ((s.t, "crescendo" if s.cresce > 0 else "diminuendo"), (fim, "stop")):
        d = _direcao(lugar, "above" if s.lado > 0 else "below")
        _el(_el(d, "direction-type"), "wedge", type=tipo, number=str(numero))
        lugar.inserir(t, pauta, d, fim=tipo == "stop")
