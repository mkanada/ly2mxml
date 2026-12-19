"""Dinâmicas, textos, andamentos, trinados e saltos, postos no MusicXML pronto.

Cada símbolo impresso pelo LilyPond (linha `simbolo` da captura) vira uma `<direction>` no instante
exato dele, mesmo quando não há nota ali (um `s4\\f` ou um contexto `\\new Dynamics`).
"""
import re
from bisect import bisect_right
from fractions import Fraction

from .impressao import _notacoes
from .notacao import DINAMICAS

# Glifo escrito como texto (`\\markup { \\musicglyph "scripts.turn" }`): vira sinal na nota.
GLIFOS = {"scripts.turn": "turn", "scripts.trill": "trill-mark", "scripts.prall": "inverted-mordent",
          "scripts.mordent": "mordent", "scripts.ufermata": "fermata", "scripts.dfermata": "fermata",
          "scripts.sforzato": "accent"}
# Sinal escrito fora das vozes (num contexto `Dynamics`): nome do LilyPond -> elemento.
SINAIS = {"accent": "accent", "staccato": "staccato", "tenuto": "tenuto", "marcato": "strong-accent",
          "fermata": "fermata", "trill": "trill-mark", "prall": "inverted-mordent", "mordent": "mordent",
          "turn": "turn"}
MARCAS = {"scripts.segno": "segno", "scripts.coda": "coda"}      # viram <direction>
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
        self.pautas = sorted({int(n.findtext("staff", "1")) for n in self.parte.iter("note")})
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

    def inserir(self, t, pauta, direcao, fim=False, em_ordem=False):
        """Põe a `<direction>` antes da primeira nota da pauta em `t`; sem nota ali, no fim do
        compasso, com `<backup>`. Com `em_ordem`, sempre no fim do compasso: o leitor casa o começo
        e o fim do pedal pela ordem em que aparecem no arquivo, e não pelo instante."""
        i = self.indice(t, fim)
        compasso = self.compassos[i]
        _el(direcao, "staff", str(pauta))
        for instante, nota in self.notas(i):
            if instante == t and nota.findtext("staff", "1") == str(pauta) and not em_ordem:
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

    def nota_em(self, t, pauta, parada=False, pausa=False):
        """A nota da pauta em `t`; com `parada`, na falta dela, a última que começa antes. Com
        `pausa`, uma pausa também serve."""
        ultima = None
        for i in (self.indice(t), self.indice(t, True)):
            for instante, nota in self.notas(i):
                if nota.find("grace") is not None or nota.findtext("staff", "1") != str(pauta) \
                        or (nota.find("rest") is not None and not pausa):
                    continue
                if instante == t:
                    return nota
                if instante < t and (ultima is None or instante > ultima[0]):
                    ultima = (instante, nota)
        return ultima[1] if parada and ultima else None


def _direcao(lugar, lado):
    return lugar.parte.makeelement("direction", {"placement": lado})


def aplicar(raiz, ps, medidas, pauta_xml):
    """`pauta_xml`: número da pauta na captura → `<staff>` (as que não saem no XML não estão nele)."""
    if not ps.simbolos:
        return
    lugar = Lugar(raiz, medidas)
    abertos = {}                        # número do wedge -> instante em que termina
    # No mesmo instante, o `*` do pedal vem antes do `Ped.`.
    for s in sorted(ps.simbolos, key=lambda s: (s.t, s.nome == "SustainPedal" and "*" not in s.texto)):
        if s.pauta and s.pauta not in pauta_xml:
            continue
        pauta = pauta_xml.get(s.pauta, 1)
        if s.nome == "Hairpin":
            _grampo(lugar, s, pauta, abertos, ps.fim)
        elif s.nome in ("SustainPedal", "PianoPedalBracket"):
            _pedal(lugar, s, pauta)
        elif s.nome == "OttavaBracket":
            _oitava(lugar, s, pauta)
        elif s.nome == "TrillSpanner":
            _trinado(lugar, s, pauta)
        elif s.nome in ("SegnoMark", "CodaMark"):
            d = _direcao(lugar, "above")
            _el(_el(d, "direction-type"), "segno" if s.nome == "SegnoMark" else "coda")
            lugar.inserir(s.t, pauta, d)
        elif s.nome == "Script":
            if s.texto in SINAIS:
                _sinal(lugar, s, pauta, SINAIS[s.texto])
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
        elif glifo in GLIFOS:
            _sinal(lugar, s, pauta, GLIFOS[glifo])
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


def _sinal(lugar, s, pauta, sinal):
    """Põe `<sinal>` nas notas debaixo do símbolo."""
    articulacao = sinal in ("accent", "staccato", "tenuto", "strong-accent")
    grupo = None if sinal == "fermata" else "articulations" if articulacao else "ornaments"
    for nota in _alvos(lugar, s, pauta):
        alvo = _notacoes(nota, grupo)
        if alvo.find(sinal) is None:
            _el(alvo, sinal)


def _alvos(lugar, s, pauta):
    """As notas que levam um sinal escrito como texto."""
    if s.t >= lugar.medidas[-1].t1:                 # sobre a barra final: a última nota de cada pauta
        achadas = [lugar.nota_em(s.t, p, parada=True) for p in lugar.pautas]
    elif s.pauta:
        nota = lugar.nota_em(s.t, pauta)
        achadas = [nota if nota is not None else lugar.nota_em(s.t, pauta, pausa=True)]
    else:                                           # entre as pautas: a primeira que tem nota ali
        achadas = [n for p in lugar.pautas if (n := lugar.nota_em(s.t, p)) is not None][:1]
    return [n for n in achadas if n is not None]


def _pedal(lugar, s, pauta):
    """`Ped.` e `*`, ou as duas pontas do colchete."""
    if s.nome == "PianoPedalBracket":
        pontas = [(s.t, "start"), (s.fim, "stop")]
    else:
        pontas = [(s.t, tipo) for marca, tipo in (("*", "stop"), ("Ped", "start")) if marca in s.texto]
    colchete = "yes" if s.nome == "PianoPedalBracket" else "no"
    for t, tipo in pontas:
        if t is not None:
            d = _direcao(lugar, "below")
            _el(_el(d, "direction-type"), "pedal", type=tipo, line=colchete,
                sign="no" if colchete == "yes" else "yes")
            lugar.inserir(t, pauta, d, fim=t >= lugar.medidas[-1].t1, em_ordem=True)


def _oitava(lugar, s, pauta):
    """`\\ottava`: começa antes da primeira nota e termina depois da última debaixo da linha."""
    ultima = lugar.nota_em(s.fim, pauta, parada=True) if s.fim is not None else None
    if ultima is None:
        return
    tamanho = str(7 * abs(s.numero or 1) + 1)
    d = _direcao(lugar, "above" if s.numero >= 0 else "below")
    _el(_el(d, "direction-type"), "octave-shift", type="down" if s.numero >= 0 else "up", size=tamanho,
        number=str(pauta))
    lugar.inserir(s.t, pauta, d)
    d = _direcao(lugar, "above" if s.numero >= 0 else "below")
    _el(_el(d, "direction-type"), "octave-shift", type="stop", size=tamanho, number=str(pauta))
    _el(d, "staff", str(pauta))
    compasso = next(c for c in lugar.compassos if any(e is ultima for e in c))
    k = next(i for i, e in enumerate(compasso) if e is ultima) + 1
    while k < len(compasso) and compasso[k].tag == "note" and compasso[k].find("chord") is not None:
        k += 1
    compasso.insert(k, d)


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


def _trinado(lugar, s, pauta):
    ini = lugar.nota_em(s.t, pauta, parada=True)
    fim = lugar.nota_em(s.fim, pauta, parada=True) if s.fim is not None else None
    if ini is None:
        return
    orn = _notacoes(ini, "ornaments")
    if orn.find("trill-mark") is None:
        _el(orn, "trill-mark")
    _el(orn, "wavy-line", type="start", number="1")
    _el(_notacoes(fim if fim is not None else ini, "ornaments"), "wavy-line", type="stop", number="1")
