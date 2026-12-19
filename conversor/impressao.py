"""Ajustes no MusicXML pronto, para ele dizer o que o LilyPond imprimiu.

O music21 monta notas, vozes e compassos; o que depende do desenho (acidente, haste, barras de
colcheia, trêmulo, armadura por pauta, número de ligadura) é posto aqui, direto na árvore do XML.
Cada `<note>` sai da montagem com `id="nN"`, em que N é o número da nota na captura; a
continuação de uma nota partida na barra sai com `id="nN.K"`.
"""
import copy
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


def _notacoes(nota, grupo=None):
    """O `<notations>` da nota (e, dentro dele, o `<grupo>`), criados se preciso."""
    el = nota.find("notations")
    if el is None:
        el = _novo(nota, "notations")
    if grupo is None:
        return el
    dentro = el.find(grupo)
    if dentro is None:
        dentro = el.makeelement(grupo, {})
        el.append(dentro)
    return dentro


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


def hastes(raiz, ps):
    for nota in raiz.iter("note"):
        _tirar(nota, "stem")
        cabeca, _ = _cabeca_de(nota, ps)
        if cabeca is not None and cabeca.haste:
            _novo(nota, "stem", "up" if cabeca.haste > 0 else "down")


def feixes(raiz, ps):
    """Barras de colcheia como o LilyPond as agrupou, dentro de cada voz do MusicXML."""
    grupos = {}
    for parte in raiz.iter("part"):
        for nota in parte.iter("note"):
            _tirar(nota, "beam")
            cabeca, primeira = _cabeca_de(nota, ps)
            if cabeca is None or not primeira or not cabeca.feixe or cabeca.vao \
                    or nota.find("chord") is not None:
                continue
            grupos.setdefault((cabeca.feixe, nota.findtext("voice")), []).append((nota, cabeca.barras))
    for grupo in grupos.values():
        if len(grupo) < 2:
            continue
        for i, (nota, (esq, dir_)) in enumerate(grupo):
            antes = grupo[i - 1][1][1] if i > 0 else 0
            depois = grupo[i + 1][1][0] if i + 1 < len(grupo) else 0
            for nivel in range(1, max(esq, dir_) + 1):
                liga_antes = i > 0 and nivel <= min(max(esq, 1), max(antes, 1))
                liga_depois = i + 1 < len(grupo) and nivel <= min(max(dir_, 1), max(depois, 1))
                if liga_antes and liga_depois:
                    valor = "continue"
                elif liga_depois:
                    valor = "begin"
                elif liga_antes:
                    valor = "end"
                else:
                    valor = "forward hook" if nivel <= dir_ else "backward hook"
                _novo(nota, "beam", valor, number=str(nivel))


def tremolos(raiz, ps):
    """Traços na haste (`c4:16`) e trêmulo entre duas notas (`\\repeat tremolo`)."""
    from .montagem import TIPOS
    abertos = {}
    for nota in raiz.iter("note"):
        cabeca, primeira = _cabeca_de(nota, ps)
        if cabeca is None or not primeira:
            continue
        acorde = nota.find("chord") is not None
        if cabeca.tremolo and not acorde:
            el = _notacoes(nota, "ornaments")
            t = el.makeelement("tremolo", {"type": "single"})
            t.text = str(cabeca.tremolo)
            el.append(t)
        if cabeca.vao:
            # Cada nota é escrita com o valor do trêmulo inteiro e dura a metade.
            nota.find("type").text = TIPOS[cabeca.fig]
            _tirar(nota, "time-modification")
            tm = _novo(nota, "time-modification")
            for tag, texto in (("actual-notes", "2"), ("normal-notes", "1")):
                el = tm.makeelement(tag, {})
                el.text = texto
                tm.append(el)
            notacoes = nota.find("notations")
            if notacoes is not None:
                _tirar(notacoes, "tuplet")
            if not acorde:
                tipo = "stop" if cabeca.feixe in abertos else "start"
                abertos[cabeca.feixe] = True
                el = _notacoes(nota, "ornaments")
                t = el.makeelement("tremolo", {"type": tipo})
                t.text = str(max(cabeca.barras))
                el.append(t)


def quialteras(raiz, ps, grupos):
    """Um `<tuplet>` por quiáltera e por compasso; o número só aparece onde o LilyPond o imprimiu.

    `grupos`: ver `montagem._grupos`. Toda nota de quiáltera fica dentro de um grupo, mesmo com o
    número escondido: sem o `<tuplet>`, o leitor conta o valor cheio dela.
    """
    visiveis = {(s.voz, s.t): s.numero for s in ps.simbolos if s.nome == "TupletNumber"}
    prontos = []

    def marcar(grupo, chave):
        prontos.append((grupo, chave))

    def escrever(grupo, numero):
        mostra = numero is not None
        for nota, tipo in ((grupo[0], "start"), (grupo[-1], "stop")):
            atributos = {"number": "1", "type": tipo}
            if tipo == "start" and not mostra:
                atributos.update({"bracket": "no", "show-number": "none"})
            el = _notacoes(nota)
            tuplet = el.makeelement("tuplet", atributos)
            el.insert(0 if tipo == "start" else len(el), tuplet)
            if tipo == "start" and mostra and nota.findtext("time-modification/actual-notes") != str(numero):
                # Quiáltera dentro de quiáltera: a razão da nota é a das duas juntas.
                atual = tuplet.makeelement("tuplet-actual", {})
                n = atual.makeelement("tuplet-number", {})
                n.text = str(numero)
                atual.append(n)
                tuplet.append(atual)

    for compasso in raiz.iter("measure"):
        por_voz = {}
        for nota in compasso.iter("note"):
            for el in nota.findall("notations"):
                _tirar(el, "tuplet")
                if len(el) == 0:
                    nota.remove(el)
            if nota.find("chord") is None and nota.find("grace") is None:
                por_voz.setdefault(nota.findtext("voice"), []).append(nota)
        for notas in por_voz.values():
            grupo, atual = [], None
            for nota in notas + [None]:
                chave = None
                tm = nota.find("time-modification") if nota is not None else None
                if tm is not None and nota.find("notations/ornaments/tremolo[@type!='single']") is None:
                    chave = grupos.get(nota.get("id")) or (tm.findtext("actual-notes"), tm.findtext("normal-notes"))
                if chave != atual and grupo:
                    marcar(grupo, atual)
                    grupo = []
                atual = chave
                if chave is not None:
                    grupo.append(nota)
    # Uma quiáltera que passa de uma pauta para a outra vira dois grupos: o número sai só no maior.
    maior = {}
    for k, (grupo, chave) in enumerate(prontos):
        if len(chave) == 5 and chave[:2] in visiveis and len(grupo) > len(prontos[maior[chave]][0] if chave in maior else ()):
            maior[chave] = k
    for k, (grupo, chave) in enumerate(prontos):
        escrever(grupo, visiveis[chave[:2]] if maior.get(chave) == k else None)


def pausas(raiz, ps, ids):
    """Esconde as pausas que o LilyPond não desenhou. `ids`: ver `montagem._ids`."""
    escondidas = {c[3] for s in ps.simbolos if s.nome == "Rest" for c in ids.get((s.t, s.g), [])
                  if c[0] == s.voz and not c[2]}
    for nota in raiz.iter("note"):
        if nota.get("id") in escondidas:
            nota.set("print-object", "no")


def formulas(raiz, ps, medidas):
    """A fórmula de compasso aparece onde foi impressa; a escondida fica, com `print-object="no"`."""
    impressas = {s.t for s in ps.simbolos if s.nome == "TimeSignature"}
    for parte in raiz.iter("part"):
        ultima = None
        for compasso, md in zip(parte.findall("measure"), medidas):
            aqui = compasso.findall("attributes/time")
            if aqui:
                ultima = aqui[0]
            elif ultima is not None and md.t0 in impressas:
                at = compasso.find("attributes")        # repetida de propósito na partitura
                if at is None:
                    at = compasso.makeelement("attributes", {})
                    compasso.insert(0, at)
                nova = copy.deepcopy(ultima)
                at.insert(sum(e.tag in ("divisions", "key") for e in at), nova)
                aqui = [nova]
            for el in aqui:
                el.attrib.pop("print-object", None)
                if md.t0 not in impressas:
                    el.set("print-object", "no")


def dedilhado(raiz, ps, soltos):
    """Cada dedo na nota dele. `soltos`: dedos escritos no acorde inteiro (`<c e>-4-2`), pelo número
    da primeira nota; vão para a primeira nota do acorde."""
    for nota in raiz.iter("note"):
        _, primeira = _cabeca_de(nota, ps)
        if not primeira:
            continue
        n = int(nota.get("id")[1:])
        for dedo in ps.dedos.get(n, []) + soltos.get(n, []):
            tec = _notacoes(nota, "technical")
            f = tec.makeelement("fingering", {})
            f.text = str(dedo)
            tec.append(f)


def armaduras(raiz, ps, pautas, quintas):
    """Armadura de cada pauta em todo compasso em que ela muda.

    `quintas`: `{pauta: {compasso: nº de acidentes}}`, com a pauta contada a partir de 1.
    """
    for parte in raiz.iter("part"):
        for indice, compasso in enumerate(parte.findall("measure")):
            for at in compasso.findall("attributes"):
                _tirar(at, "key")
            novas = {s: q[indice] for s, q in quintas.items() if indice in q}
            if not novas:
                continue
            at = compasso.find("attributes")
            if at is None or list(compasso).index(at) > 0 and compasso[0].tag in ("note", "backup"):
                at = compasso.makeelement("attributes", {})
                compasso.insert(0, at)
            iguais = len(novas) == pautas and len(set(novas.values())) == 1
            posicao = 1 if at.find("divisions") is not None else 0
            for s in ([None] if iguais else sorted(novas)):
                k = at.makeelement("key", {} if s is None else {"number": str(s)})
                f = k.makeelement("fifths", {})
                f.text = str(next(iter(novas.values())) if s is None else novas[s])
                k.append(f)
                at.insert(posicao, k)
                posicao += 1


def ligaduras(raiz, ps, ids):
    """Ligaduras de expressão e de frase, com as duas pontas que o LilyPond imprimiu.

    `ids`: ver `montagem._ids`. As que ficam abertas ao mesmo tempo recebem números diferentes,
    porque o leitor pareia começo e fim pelo número, na parte inteira.
    """
    notas = {n.get("id"): (i, n) for i, n in enumerate(raiz.iter("note")) if n.get("id")}

    notas_da_voz = {}
    for q, lista in ids.items():
        for voz, _, nota, primeiro, ultimo in lista:
            if nota:
                notas_da_voz.setdefault(voz, []).append((q, (primeiro, ultimo)))

    def ponta(s, t, g, ultimo):
        candidatos = ids.get((t, g), [])
        # A própria voz, depois a própria pauta; nota antes de pausa.
        c = min(candidatos, default=None, key=lambda c: (not c[2], c[0] != s.voz, c[1] != s.pauta))
        if c is None or not c[2]:
            # Presa a uma pausa: o leitor não a desenha. Vai para a nota vizinha, dentro da ligadura.
            dentro = [(q, i) for q, i in notas_da_voz.get(s.voz, []) if (s.t, s.g) <= q <= (s.fim, s.fimg)]
            if not dentro:
                return None
            q, i = (max if ultimo else min)(dentro)
            return notas.get(i[1 if ultimo else 0])
        return notas.get(c[4 if ultimo else 3])

    pares = []
    for s in ps.simbolos:
        if s.nome in ("Slur", "PhrasingSlur") and s.fim is not None:
            ini, fim = ponta(s, s.t, s.g, False), ponta(s, s.fim, s.fimg, True)
            if ini and fim and ini[0] != fim[0]:
                pares.append((s.t, s.fim, ini, fim))
    usados = []                         # (número, t0, t1, ordem0, ordem1)
    for t0, t1, ini, fim in sorted(pares, key=lambda p: (p[0], p[1], p[2][0])):
        o0, o1 = sorted((ini[0], fim[0]))
        ocupados = {n for n, a0, a1, b0, b1 in usados
                    if (a0 < t1 and t0 < a1) or (b0 <= o1 and o0 <= b1 and not (b1 == o0 or o1 == b0))}
        n = next(k for k in range(1, 99) if k not in ocupados)
        usados.append((n, t0, t1, o0, o1))
        for (_, nota), tipo in ((fim, "stop"), (ini, "start")):
            el = _notacoes(nota)
            # O fim de uma ligadura vem antes do começo da seguinte, na mesma nota.
            el.insert(0 if tipo == "stop" else len(el), el.makeelement("slur", {"type": tipo,
                                                                               "number": str(n)}))
