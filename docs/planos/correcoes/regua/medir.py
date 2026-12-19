#!/usr/bin/env python3
"""Régua das correções: converte a amostra e compara o MusicXML com o que o LilyPond imprimiu.

Uso (na raiz do projeto, com .venv/bin/python):
    docs/planos/correcoes/regua/medir.py                          as 50 peças; uma linha `campo=erros` por campo
    docs/planos/correcoes/regua/medir.py --pecas 05,12            só estas
    docs/planos/correcoes/regua/medir.py --pecas 05 --campo acidentes    lista cada erro
    docs/planos/correcoes/regua/medir.py --por-peca               tabela por peça
    docs/planos/correcoes/regua/medir.py --sem-converter          mede de novo o que já está em saida/regua
    docs/planos/correcoes/regua/medir.py --amostra final          as 50 peças da prova final (só no último passo)

Cada campo conta ERROS: símbolo que falta, que sobra ou que está no lugar errado. Zero é perfeito.
A conversão roda isolada com `bwrap` (sem rede, disco só de leitura), porque um .ly é um programa.
Sai com status 0 quando conseguiu medir, qualquer que seja o resultado.
"""
import argparse
import gzip
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction as F
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[3]
SAIDA = RAIZ / "saida" / "regua"
CAMPOS = ["sem_saida", "notas", "valores", "pausas", "formulas", "quialteras", "acidentes", "armaduras",
          "claves", "oitavas", "hastes", "tremolos", "dinamicas", "pedais", "repeticoes", "ligaduras",
          "sinais", "dedos", "textos", "avisos", "feixes"]
PASSO_NOTA = "CDEFGAB"
SUST, BEM = [3, 0, 4, 1, 5, 2, 6], [6, 2, 5, 1, 4, 0, 3]

# Nome do sinal no LilyPond -> elementos do MusicXML (qualquer um da lista serve).
SINAIS = {
    "staccato": ["staccato"], "staccatissimo": ["staccatissimo", "spiccato"], "accent": ["accent"],
    "tenuto": ["tenuto"], "marcato": ["strong-accent"], "portato": ["detached-legato", "tenuto"],
    "fermata": ["fermata"], "shortfermata": ["fermata"], "longfermata": ["fermata"],
    "trill": ["trill-mark"], "mordent": ["mordent"], "prall": ["inverted-mordent"],
    "prallprall": ["inverted-mordent"], "upprall": ["inverted-mordent"], "downprall": ["inverted-mordent"],
    "prallup": ["inverted-mordent"], "pralldown": ["inverted-mordent"], "lineprall": ["inverted-mordent"],
    "upmordent": ["mordent"], "downmordent": ["mordent"], "prallmordent": ["mordent"],
    "turn": ["turn"], "reverseturn": ["inverted-turn"], "upbow": ["up-bow"], "downbow": ["down-bow"],
    "segno": ["segno"], "coda": ["coda"], "varcoda": ["coda"],
}
# Sinal escrito como texto (`\\markup { \\musicglyph "scripts.turn" }`).
GLIFO_SINAL = {"scripts.turn": "turn", "scripts.trill": "trill", "scripts.prall": "prall",
               "scripts.mordent": "mordent", "scripts.ufermata": "fermata", "scripts.dfermata": "fermata",
               "scripts.sforzato": "accent", "scripts.segno": "segno", "scripts.coda": "coda"}
TIPOS = {"breve": -1, "whole": 0, "half": 1, "quarter": 2, "eighth": 3, "16th": 4, "32nd": 5, "64th": 6,
         "128th": 7, "256th": 8}
GLIFO = re.compile(r"\b(?:scripts|accidentals|noteheads|rests|flags|clefs|dots|pedal|timesig)\.[\w.]+")


def norm(texto):
    """Texto comparável: sem glifos, acentos, espaços e pontuação; em minúsculas."""
    t = unicodedata.normalize("NFKD", GLIFO.sub(" ", texto or ""))
    return "".join(c for c in t.lower() if c.isalnum())


# ---------------------------------------------------------------------------
# O que o LilyPond imprimiu
# ---------------------------------------------------------------------------

def ler_gabarito(arq):
    """Uma lista de fatos por partitura com notas; pauta renumerada de 1 a n (0: fora de pauta)."""
    por_p = defaultdict(list)
    with gzip.open(arq, "rt", encoding="utf-8") as f:
        for linha in f:
            e = json.loads(linha)
            por_p[e["p"]].append(e)
    partituras = []
    for p in sorted(por_p):
        linhas = por_p[p]
        if not any(e["s"] == "NoteHead" for e in linhas):
            continue
        # Pauta sem nenhuma nota não conta: o LilyPond costuma escondê-la.
        com_nota = {e["pauta"] for e in linhas if e["s"] == "NoteHead"}
        pautas = [e["pauta"] for e in linhas
                  if e["s"] == "pauta" and F(str(e["t"])) <= 0 and e["pauta"] in com_nota]
        mapa = {n: i for i, n in enumerate(sorted(pautas), 1)}
        mapa[0] = 0
        boas = []
        for e in linhas:
            if e["s"] in ("pauta", "fim"):
                continue
            if e["pauta"] not in mapa:
                continue                # ossia: pauta criada no meio da peça, fora do escopo
            e["pauta"] = mapa[e["pauta"]]
            e["t"], e["g"] = F(str(e["t"])), F(str(e["g"]))
            for k in ("ini", "fim"):
                if k in e:
                    e[k] = None if e[k] == "nada" else F(str(e[k]))
            boas.append(e)
        partituras.append(boas)
    return partituras


# ---------------------------------------------------------------------------
# O que o MusicXML diz
# ---------------------------------------------------------------------------

def ler_xml(arq):
    """Os mesmos fatos, lidos do MusicXML como um leitor faria. Tempo em semibreves."""
    x = defaultdict(list)
    for parte in ET.parse(arq).getroot().iter("part"):
        div, inicio, abertas, feixe, adiantadas, grupos = 1, F(0), {}, {}, {}, {}
        ultima_arm, ultima_clave = {}, {}
        for m in parte.findall("measure"):
            t = maior = ult = inicio
            x["ligadura"] += [(None, t1) for t1 in adiantadas.values()]
            adiantadas = {}
            for e in m:
                if e.tag == "attributes":
                    if e.find("divisions") is not None:
                        div = int(e.findtext("divisions"))
                    for k in e.findall("key"):
                        pautas = [int(k.get("number"))] if k.get("number") else [1, 2, 3, 4]
                        for s in pautas:
                            ultima_arm[s] = int(k.findtext("fifths"))
                            x["armadura"].append((s, t, ultima_arm[s]))
                    for k in e.findall("clef"):
                        s = int(k.get("number") or 1)
                        ultima_clave[s] = (k.findtext("sign"), int(k.findtext("line") or 0))
                        x["clave"].append((s, t) + ultima_clave[s])
                    for k in e.findall("time"):
                        if k.get("print-object") != "no" and k.find("beats") is not None:
                            x["formula"].append((t, f"({k.findtext('beats')} . {k.findtext('beat-type')})"))
                elif e.tag in ("backup", "forward"):
                    d = F(int(e.findtext("duration")), div * 4)
                    t += d if e.tag == "forward" else -d
                elif e.tag == "barline":
                    for r in e.findall("repeat"):
                        x["repete"].append((r.get("direction"), m, inicio))
                    for c in e.findall("ending"):
                        x["casa"].append((c.get("type"), c.get("number"), inicio, m))
                elif e.tag == "direction":
                    # `<offset>` não conta: o Verovio o ignora e desenha no instante em que a direção está.
                    s, td = int(e.findtext("staff") or 1), t
                    for dt in e.findall("direction-type"):
                        for f in dt:
                            if f.tag == "dynamics":
                                for d in f:
                                    x["dinamica"].append((td, d.text if d.tag == "other-dynamics" else d.tag))
                            elif f.tag == "wedge" and f.get("type") in ("crescendo", "diminuendo"):
                                x["grampo"].append((td, f.get("type")))
                            elif f.tag == "words":
                                x["texto"].append((td, f.text or ""))
                            elif f.tag in ("segno", "coda"):
                                x["sinal"].append((s, td, f.tag))
                            elif f.tag == "metronome":
                                x["metronomo"].append((td, f.findtext("per-minute") or ""))
                            elif f.tag == "pedal":
                                for tipo in {"change": ("stop", "start")}.get(f.get("type"), (f.get("type"),)):
                                    x["pedal"].append((td, tipo))
                            elif f.tag == "octave-shift":
                                x["oitava"].append((s, td, f.get("type")))
                            elif f.tag == "rehearsal":
                                x["texto"].append((td, f.text or ""))
                elif e.tag == "note":
                    graca = e.find("grace") is not None
                    d = F(0) if graca else F(int(e.findtext("duration") or 0), div * 4)
                    if e.find("chord") is None:
                        ult = t
                        t += d
                    s = int(e.findtext("staff") or 1)
                    n = dict(pauta=s, t=ult, graca=graca, comp=len(x["compasso"]), voz=e.findtext("voice"), oculta=e.get("print-object") == "no",
                             pausa=e.find("rest") is not None, acid=e.findtext("accidental"),
                             tipo=TIPOS.get(e.findtext("type")), pontos=len(e.findall("dot")), dur=d,
                             inteira=e.find("rest") is not None and e.find("rest").get("measure") == "yes",
                             parte_de=any(i.get("type") == "start" for i in e.findall("tie")),
                             haste={"up": 1, "down": -1}.get(e.findtext("stem"), 0),
                             chega=any(i.get("type") == "stop" for i in e.findall("tie")))
                    p = e.find("pitch")
                    if p is not None:
                        n.update(nota=PASSO_NOTA.index(p.findtext("step")), oit=int(p.findtext("octave")) - 4,
                                 alt=int(float(p.findtext("alter") or 0)))
                        x["nota"].append(n)
                    elif n["pausa"] and not n["oculta"] and not graca:
                        x["pausa"].append(n)
                    v = (parte.get("id"), n["voz"])
                    modificada = e.find("time-modification") is not None and not graca
                    for k in e.findall("notations/tuplet"):
                        if k.get("type") == "start":
                            q = k.findtext("tuplet-actual/tuplet-number") or e.findtext("time-modification/actual-notes")
                            grupos.setdefault(v, {})[k.get("number") or "1"] = (ult, int(q or 0), k.get("show-number"))
                    if modificada and not grupos.get(v) and e.find("notations/ornaments/tremolo") is None \
                            and e.find("chord") is None and not n["oculta"]:
                        x["sem_grupo"].append(ult)
                    for k in e.findall("notations/tuplet"):
                        if k.get("type") == "stop" and (k.get("number") or "1") in grupos.get(v, {}):
                            ini, q, mostra = grupos[v].pop(k.get("number") or "1")
                            if mostra != "none":
                                x["quialtera"].append((ini, ult, q))
                    b = next((b.text for b in e.findall("beam") if b.get("number", "1") == "1"), None)
                    if b and not graca:
                        v = (parte.get("id"), n["voz"])
                        if b == "begin":
                            feixe[v] = []
                        feixe.setdefault(v, []).append(ult)
                        if b == "end":
                            x["feixe"].append(tuple(feixe.pop(v)))
                    for nt in e.findall("notations"):
                        for f in nt:
                            if f.tag == "slur":
                                num = f.get("number") or "1"
                                if f.get("type") == "start":
                                    if num in adiantadas:      # o fim veio antes, noutra voz
                                        x["ligadura"].append((ult, adiantadas.pop(num)))
                                        continue
                                    if num in abertas:
                                        x["ligadura"].append((abertas[num], None))
                                    abertas[num] = ult
                                elif f.get("type") == "stop":
                                    if num in abertas:
                                        x["ligadura"].append((abertas.pop(num), ult))
                                    else:
                                        adiantadas[num] = ult
                            elif f.tag == "fermata":
                                x["sinal"].append((s, ult, "fermata"))
                            elif f.tag == "arpeggiate":
                                x["sinal"].append((s, ult, "arpeggiate"))
                            elif f.tag == "technical":
                                for i in f:
                                    if i.tag == "fingering":
                                        x["dedo"].append((s, ult, (i.text or "").strip()))
                                    else:
                                        x["sinal"].append((s, ult, i.tag))
                            elif f.tag in ("articulations", "ornaments"):
                                for i in f:
                                    if i.tag == "tremolo":
                                        if i.get("type", "single") == "single":
                                            x["tremolo"].append((s, ult, int(i.text or 0)))
                                        elif i.get("type") == "start":
                                            x["tremolo2"].append((s, ult))
                                    elif i.tag == "wavy-line":
                                        x["onda"].append((s, ult, i.get("type")))
                                    else:
                                        x["sinal"].append((s, ult, i.tag))
                maior = max(maior, t)
            x["compasso"].append((inicio, maior, m))
            inicio = maior
        for num, t0 in abertas.items():
            x["ligadura"].append((t0, None))
        x["ligadura"] += [(None, t1) for t1 in adiantadas.values()]
    # Pautas renumeradas como no gabarito: só as que têm notas.
    mapa = {s: i for i, s in enumerate(sorted({n["pauta"] for n in x["nota"]}), 1)}
    for n in x["nota"] + x["pausa"]:
        n["pauta"] = mapa.get(n["pauta"], 99)
    for tipo in ("armadura", "clave", "sinal", "dedo", "tremolo", "tremolo2", "onda", "oitava"):
        x[tipo] = [(mapa.get(i[0], 99),) + tuple(i[1:]) for i in x[tipo]]
    return x


# ---------------------------------------------------------------------------
# Comparação: cada função devolve a lista de erros do campo, em texto
# ---------------------------------------------------------------------------

def _dif(esperado, obtido, rotulo=str):
    """Erros entre dois multiconjuntos: o que falta e o que sobra."""
    a, b = Counter(esperado), Counter(obtido)
    return ([f"falta {rotulo(k)}" for k in sorted((a - b).elements(), key=str)]
            + [f"sobra {rotulo(k)}" for k in sorted((b - a).elements(), key=str)])


def comparar(g, x, onde):
    """`{campo: [erro em texto]}` de uma partitura."""
    erros = {c: [] for c in CAMPOS}
    de = lambda *tipos: [e for e in g if e["s"] in tipos]

    def lugar(t):
        return onde(t) if t is not None else "?"

    def fim_peca(x):
        return max([t1 for _, t1, _ in x["compasso"]] or [F(0)])

    rot_t = lambda k: f"{lugar(k[0])} {k[1]}"

    # Notas: casadas por pauta, instante, apojatura e altura.
    nome = lambda k: f"{lugar(k[1])} pauta {k[0]} {PASSO_NOTA[k[3]]}{k[4] + 4}{k[5]:+d}{' apojatura' if k[2] else ''}"
    chave_g = lambda e: (e["pauta"], e["t"], e["g"] != 0, e["nota"], e["oit"], int(F(str(e["alt"]))))
    chave_x = lambda n: (n["pauta"], n["t"], n["graca"], n["nota"], n["oit"], n["alt"])
    gs, xs = defaultdict(list), defaultdict(list)
    for e in de("NoteHead"):
        gs[chave_g(e)].append(e)
    for n in x["nota"]:
        xs[chave_x(n)].append(n)
    # `\\afterGrace`: o LilyPond a desenha dentro da nota; o MusicXML a escreve depois dela, no mesmo compasso.
    deslocadas = set()
    for k in [k for k in gs if k[2] and k not in xs]:
        perto = [j for j in xs if j not in gs and j[2] and j[0] == k[0] and j[3:] == k[3:] and 0 < j[1] - k[1] <= 1]
        if perto:
            j = min(perto, key=lambda j: j[1])
            xs[k] = xs.pop(j)
            ini, ate, _ = x["compasso"][xs[k][0]["comp"]]
            if ini <= k[1] < ate:
                deslocadas.add((k[1], j[1]))
            else:
                erros["notas"].append(f"no compasso errado: {nome(k)}")
    for k in sorted(set(gs) | set(xs), key=str):
        a, b = gs.get(k, []), xs.get(k, [])
        if len(a) > len(b):
            erros["notas"] += [f"falta {nome(k)}"] * (len(a) - len(b))
        elif len(b) > len(a):
            # Nota que atravessa a barra: o MusicXML a escreve de novo, ligada.
            sobra = len(b) - len(a) - sum(n["chega"] for n in b if not a)
            erros["notas"] += [f"sobra {nome(k)}"] * max(0, sobra)
        if not a or not b:
            continue
        # Acidente: conta o grupo (num uníssono de duas vozes o acidente sai uma vez só).
        qa, qb = any(e["acid"] for e in a), any(n["acid"] for n in b)
        if qa != qb:
            erros["acidentes"].append(f"{'falta em' if qa else 'sobra em'} {nome(k)}")
        if not k[2]:
            # Valor escrito. A nota partida na barra (ligada onde o LilyPond não ligou) fica de fora.
            va = Counter((e["log"], e["pontos"], bool(e["lig"])) for e in a)
            vb = Counter((n["tipo"], n["pontos"], bool(n["parte_de"])) for n in b)
            partida = any(n["parte_de"] for n in b) and not any(e["lig"] for e in a)
            if not partida:
                erros["valores"] += [f"errado em {nome(k)}: era {v}" for v in (va - vb).elements()]
            ha = Counter(e["haste"] for e in a if e["haste"])
            hb = Counter(n["haste"] for n in b if n["haste"])
            faltam = sum((ha - hb).values())
            erros["hastes"] += [f"errada em {nome(k)}"] * faltam

    # Pausas impressas: pauta, instante e valor. A de compasso inteiro vale "inteira".
    pausas_g = [(e["pauta"], e["t"], e["log"], e["pontos"]) for e in de("Rest") if e["g"] == 0]
    longas = [(e["pauta"], e["t"], e["fim"]) for e in de("MultiMeasureRest")]
    pausas_x, cobertas = [], set()
    for n in x["pausa"]:
        valor = (0, 0) if n["inteira"] else (n["tipo"], n["pontos"])
        dentro = [l for l in longas if l[0] == n["pauta"] and l[1] <= n["t"] < (l[2] or fim_peca(x))]
        if dentro and valor == (0, 0):
            cobertas.add(dentro[0])
        else:
            pausas_x.append((n["pauta"], n["t"]) + valor)
    erros["pausas"] = (_dif(pausas_g, pausas_x, lambda k: f"{lugar(k[1])} pauta {k[0]} valor {k[2]} pontos {k[3]}")
                       + [f"falta {lugar(t)} pauta {s} de compasso inteiro" for s, t, f in longas
                          if (s, t, f) not in cobertas])

    # Fórmula de compasso e números de quiáltera.
    erros["formulas"] = _dif({(e["t"], e["fracao"]) for e in de("TimeSignature") if e["t"] < fim_peca(x)},
                             set(x["formula"]), lambda k: f"{lugar(k[0])} {k[1]}")
    # A que muda de pauta no meio sai em vozes diferentes: o número vale num pedaço dela.
    tup_g, tup_x = [(e["ini"], e["fim"], e["n"]) for e in de("TupletNumber") if e["visivel"]], []
    sobram = Counter(tup_g) - Counter(x["quialtera"])
    for k in x["quialtera"]:
        inteira = next((g for g in +sobram if g[0] <= k[0] and k[1] <= g[1] and g[2] == k[2]), None)
        if k not in tup_g and inteira:
            sobram[inteira] -= 1
            k = inteira
        tup_x.append(k)
    erros["quialteras"] = _dif(tup_g, tup_x, lambda k: f"{lugar(k[0])} número {k[2]} até {lugar(k[1])}")
    erros["quialteras"] += [f"nota de quiáltera fora de grupo em {lugar(t)}" for t in x["sem_grupo"]]

    # Oitava: começo exato; o fim fica depois da última nota debaixo dela e até a seguinte.
    resto = sorted(x["oitava"], key=lambda i: i[1])
    for e in de("OttavaBracket"):
        tipo = "down" if int(F(str(e["dir"]))) > 0 else "up"
        dur = max([n["dur"] for n in x["nota"] if n["pauta"] == e["pauta"] and n["t"] == e["fim"]] or [F(0)])
        ultima = max([n["t"] for n in x["nota"] if n["pauta"] == e["pauta"] and n["t"] <= e["fim"]] or [F(0)])
        ini = next((i for i in resto if i == (e["pauta"], e["t"], tipo)), None)
        fim_x = next((i for i in resto if i[0] == e["pauta"] and i[2] == "stop"
                      and ultima < i[1] <= e["fim"] + dur), None)
        for i, que in ((ini, "começo"), (fim_x, "fim")):
            if i:
                resto.remove(i)
            else:
                erros["oitavas"].append(f"falta o {que} da que vai de {lugar(e['t'])} a {lugar(e['fim'])} pauta {e['pauta']}")
    erros["oitavas"] += [f"sobra {tipo} em {lugar(t)} pauta {s}" for s, t, tipo in resto]

    # Pedal: "Ped." e começo do colchete abrem; "*" e fim do colchete fecham.
    ped_g = set()
    for e in de("SustainPedal", "PianoPedalBracket"):
        if e["s"] == "PianoPedalBracket":
            ped_g |= {(e["t"], "start"), (e["fim"], "stop")}
        else:
            ped_g |= {(e["t"], tipo) for marca, tipo in (("*", "stop"), ("Ped", "start")) if marca in e["texto"]}
    erros["pedais"] = _dif(ped_g, set(x["pedal"]), rot_t)

    # Armadura e clave: só as mudanças, por pauta.
    def mudancas(itens, inicial=None):
        saida, ant = [], defaultdict(lambda: inicial)
        for s, t, v in sorted(itens, key=lambda i: (i[0], i[1])):
            if saida and saida[-1][:2] == (s, t):
                saida.pop()
                ant[s] = next((i[2] for i in reversed(saida) if i[0] == s), inicial)
            if ant[s] != v:
                saida.append((s, t, v))
                ant[s] = v
        return saida

    def quintas(alts):
        ns = {a[0]: F(str(a[1])) for a in alts}
        for n in range(1, 8):
            if ns == {k: F(1) for k in SUST[:n]}:
                return n
            if ns == {k: F(-1) for k in BEM[:n]}:
                return -n
        return 0 if not ns else "fora do padrão"

    pautas = {e["pauta"] for e in de("NoteHead")}
    fim = max([t1 for _, t1, _ in x["compasso"]] or [F(0)])
    arm_g = mudancas([(e["pauta"], e["t"], quintas(e["alts"])) for e in de("KeySignature") if e["pauta"]], 0)
    arm_x = mudancas([i for i in x["armadura"] if i[0] in pautas], 0)
    fora = {s for s, _, v in arm_g if v == "fora do padrão"}
    rot = lambda k: f"{lugar(k[1])} pauta {k[0]} {k[2]}"
    erros["armaduras"] = _dif([i for i in arm_g if i[0] not in fora and i[1] < fim],
                              [i for i in arm_x if i[0] not in fora], rot)
    linha = {"clefs.G": ("G", 4), "clefs.F": ("F", 4), "clefs.C": ("C", 6)}
    cl_g = []
    for e in de("Clef"):
        glifo = e["glifo"].replace("_change", "")
        if e["pauta"] and glifo in linha:
            cl_g.append((e["pauta"], e["t"], (linha[glifo][0], (int(F(str(e["pos"]))) + 6) // 2)))
    cl_g = [i for i in mudancas(cl_g) if i[1] < fim]
    cl_x = mudancas([(s, t, (a, b)) for s, t, a, b in x["clave"] if s in pautas])
    erros["claves"] = _dif(cl_g, cl_x, rot)

    # Trêmulos.
    rot2 = lambda k: f"{lugar(k[1])} pauta {k[0]}"
    erros["tremolos"] = (
        _dif({(e["pauta"], e["t"]) for e in de("StemTremolo")}, {(s, t) for s, t, _ in x["tremolo"]}, rot2)
        + [f"{i} (entre duas notas)" for i in
           _dif({(e["pauta"], e["t"]) for e in de("Beam") if int(e["gap"]) > 0},
                {(s, t) for s, t in x["tremolo2"]}, rot2)])

    # Dinâmica: o texto pode sair como <dynamics> ou, se não for padrão, como <words>.
    rot3 = lambda k: f"{lugar(k[0])} {k[1]}"
    din_g = Counter((e["t"], norm(e["texto"])) for e in de("DynamicText") if norm(e["texto"]))
    din_x = Counter((t, norm(d)) for t, d in x["dinamica"])
    txt_x = Counter((t, norm(w)) for t, w in x["texto"] if norm(w))
    usadas = (din_g - din_x) & txt_x
    txt_x -= usadas
    din_x += usadas
    grampos_g = {(e["t"], "crescendo" if int(F(str(e["dir"]))) > 0 else "diminuendo") for e in de("Hairpin")}
    erros["dinamicas"] = (_dif(set(din_g), set(din_x), rot3) + _dif(grampos_g, set(x["grampo"]), rot3))

    # Repetições, casas e saltos.
    rep_g = set()
    for e in de("BarLine"):
        gl = e["glifo"].split("-")[0]          # `.|:-|`: depois do `-` vem só o desenho de fim de linha
        if ":" in gl and e["pauta"]:
            meio = gl.strip("[]|.")
            if gl.startswith(":") or meio.startswith(":") and not gl.endswith(":"):
                rep_g.add(("backward", e["t"]))
            if gl.endswith(":") and e["t"] < fim:
                rep_g.add(("forward", e["t"]))
    rep_x = {(d, ini if d == "forward" else next(b for a, b, mm in x["compasso"] if mm is m))
             for d, m, ini in x["repete"]}
    # Repetição na barra inicial não é desenhada: aceita dos dois jeitos.
    rep_g.discard(("forward", F(0)))
    rep_x.discard(("forward", F(0)))
    casas_g = {(e["t"], re.sub(r"\D", "", e["texto"])) for e in de("VoltaBracket")}
    casas_x = {(ini, re.sub(r"\D", "", n or "")) for tipo, n, ini, _ in x["casa"] if tipo == "start"}
    erros["repeticoes"] = (_dif(rep_g, rep_x, lambda k: f"{lugar(k[1])} {k[0]}")
                           + _dif(casas_g, casas_x, lambda k: f"{lugar(k[0])} casa {k[1]}"))
    for e in de("JumpScript"):
        k = (e["t"], norm(e["texto"]))
        perto = [i for i in txt_x if i[1] == k[1]]
        if not perto:
            erros["repeticoes"].append(f"falta {lugar(e['t'])} {e['texto']}")
        else:
            txt_x[perto[0]] -= 1
    marcas = Counter(("segno" if e["s"] == "SegnoMark" else "coda") for e in de("SegnoMark", "CodaMark"))
    tem = Counter(s for _, _, s in x["sinal"] if s in ("segno", "coda"))
    nos_scripts = Counter(SINAIS[e["nome"]][0] for e in de("Script") if e["nome"] in ("segno", "coda", "varcoda"))
    erros["repeticoes"] += [f"falta {s}" for s in (marcas - (tem - nos_scripts)).elements()]

    # Ligaduras de expressão e de frase: instante do começo e do fim.
    # Presa a uma pausa, a ponta vai para a nota vizinha, dentro da ligadura.
    pausas_t = {e["t"] for e in de("Rest", "MultiMeasureRest")}
    lig_g, lig_x = [(e["t"], e["fim"]) for e in de("Slur", "PhrasingSlur") if e["t"] != e["fim"]], []
    soltas = Counter(lig_g) - Counter(x["ligadura"])
    for k in (i for i in x["ligadura"] if i[0] != i[1]):
        dona = next((g for g in +soltas if k not in lig_g and None not in g + k and k[0] < k[1]
                     and all(a == b or (a, b) in deslocadas or g[0] <= b <= g[1] and a in pausas_t
                             for a, b in zip(g, k))), None)
        if dona:
            soltas[dona] -= 1
            k = dona
        lig_x.append(k)
    erros["ligaduras"] = _dif(lig_g, lig_x,
                              lambda k: f"{lugar(k[0])} até {lugar(k[1])}")

    ultimo = x["compasso"][-1][0] if x["compasso"] else F(0)
    # Sinais presos à nota: por pauta e instante. Cada um conta uma vez por acorde.
    sin_x = set(x["sinal"])
    vistos, usados = set(), set()
    escritos = [dict(e, nome=n) for e in de("TextScript", "RehearsalMark", "TextMark",
                                                     "MultiMeasureRestText") for gl, n in GLIFO_SINAL.items()
                if re.search(re.escape(gl) + r"(?![\w.])", e["texto"])]
    for e in de("Script", "MultiMeasureRestScript") + escritos:
        aceitos = SINAIS.get(e["nome"])
        if aceitos is None or (e["pauta"], e["t"], e["nome"]) in vistos:
            continue
        vistos.add((e["pauta"], e["t"], e["nome"]))
        achou = next((a for a in aceitos if (e["pauta"], e["t"], a) in sin_x), None)
        if achou is None and (e["pauta"] == 0 or e["t"] >= fim):
            # Escrito entre as pautas, ou sobre a barra final (vai para a última nota da pauta).
            perto = next((i for a in aceitos for i in sorted(sin_x - usados) if i[2] == a and
                          (i[1] == e["t"] or e["t"] >= fim and i[1] >= ultimo and e["pauta"] in (0, i[0]))), None)
            if perto:
                usados.add(perto)
                continue
        if achou is None and e["nome"] in ("segno", "coda", "varcoda"):
            achou = next((a for a in aceitos if any(i[1:] == (e["t"], a) for i in sin_x)), None)
        if achou is None:
            erros["sinais"].append(f"falta {lugar(e['t'])} pauta {e['pauta']} {e['nome']}")
        else:
            usados.add((e["pauta"], e["t"], achou))
            if e["nome"] == "portato":
                usados.add((e["pauta"], e["t"], "staccato"))
    for e in de("Arpeggio"):
        k = (e["pauta"], e["t"], "arpeggiate")
        if k in sin_x or any(i[1:] == k[1:] for i in sin_x):
            usados |= {i for i in sin_x if i[1:] == k[1:]}
        elif (e["t"], "arp") not in vistos:
            vistos.add((e["t"], "arp"))
            erros["sinais"].append(f"falta {lugar(e['t'])} arpejo")
    for e in de("TrillSpanner"):
        if not any(s == e["pauta"] and t == e["t"] and tipo == "start" for s, t, tipo in x["onda"]):
            erros["sinais"].append(f"falta {lugar(e['t'])} pauta {e['pauta']} trinado longo")
        else:
            usados.add((e["pauta"], e["t"], "trill-mark"))
    erros["sinais"] += [f"sobra {lugar(k[1])} pauta {k[0]} {k[2]}" for k in sorted(sin_x - usados, key=str)
                        if k[2] not in ("segno", "coda")]

    # Dedilhado.
    erros["dedos"] = _dif([(e["pauta"], e["t"], e["texto"].strip()) for e in de("Fingering") if e["texto"].strip()],
                          [(s, t, d) for s, t, d in x["dedo"]], rot)

    # Textos: no mesmo instante, com as mesmas letras. Nome de glifo impresso é erro.
    txt_g = Counter()
    for e in de("TextScript", "MetronomeMark", "TextMark", "RehearsalMark", "SectionLabel", "DynamicTextSpanner",
                "SostenutoPedal", "UnaCordaPedal", "MultiMeasureRestText"):
        texto = e["texto"]
        if e["s"] == "MetronomeMark":
            texto = re.sub(r"\(?\s*[^\s()]*\s*=\s*[\d\s–-]+\)?", "", texto)    # a marca de metrônomo em si
        if norm(texto):
            txt_g[(e["t"], norm(texto))] += 1
    # O que o LilyPond põe na barra final vem antes da última nota, para não cair depois da barra.
    for k in [k for k in txt_g if k[0] >= fim]:
        perto = next((i for i in +txt_x if i[1] == k[1] and ultimo <= i[0] < fim), None)
        if perto:
            txt_x[perto] -= 1
            del txt_g[k]
        else:
            txt_g[(k[0], k[1] + " (antes da barra final)")] = txt_g.pop(k)
    erros["textos"] = _dif(txt_g, +txt_x, rot3)
    erros["textos"] += [f"glifo impresso em {lugar(t)}: {w}" for t, w in x["texto"] if GLIFO.search(w)]
    # Marcas de metrônomo impressas: instante e número.
    def numero(texto):
        m = re.search(r"=\s*(\d+)", texto or "")
        return m.group(1) if m else None
    erros["textos"] += [f"metrônomo {i}" for i in _dif(
        {(e["t"], numero(e["texto"])) for e in de("MetronomeMark") if numero(e["texto"])},
        {(t, re.sub(r"\.0$", "", n)) for t, n in x["metronomo"]}, rot3)]

    # Colcheias unidas: os instantes das notas de cada barra (sem apojaturas e sem trêmulos).
    feixes_g = [tuple(F(str(t)) for t in e["ts"] if t != "nada") for e in de("Beam")
                if F(str(e["gs"])) == 0 and int(e["gap"]) == 0]
    trem = {t for _, t in x["tremolo2"]}
    erros["feixes"] = _dif([f for f in feixes_g if len(f) > 1],
                           [f for f in x["feixe"] if not (len(f) == 2 and f[0] in trem)],
                           lambda k: f"{lugar(k[0])} {len(k)} notas até {k[-1]}")
    return erros


# ---------------------------------------------------------------------------
# Conversão isolada
# ---------------------------------------------------------------------------

def converter(x, destino):
    """Converte uma peça para `destino/NN/` dentro do bwrap. Devolve o erro em texto, ou ''."""
    pasta = destino / f"{x['n']:02d}"
    shutil.rmtree(pasta, ignore_errors=True)
    pasta.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as tmp:
        isolado = [] if os.environ.get("REGUA_SEM_BWRAP") else [
            "bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--bind", tmp, "/tmp",
            "--bind", str(pasta), str(pasta), "--unshare-net", "--unshare-pid", "--die-with-parent",
            "--setenv", "PYTHONDONTWRITEBYTECODE", "1", "--chdir", str(pasta)]
        r = subprocess.run(isolado + [sys.executable, str(RAIZ / "ly2mxml.py"), str(RAIZ / x["arq"]), "-o",
                                      str(pasta / "peca.musicxml")], capture_output=True, text=True, errors="replace")
    (pasta / "avisos.log").write_text(r.stderr, encoding="utf-8")
    return "" if r.returncode == 0 else (r.stderr.strip().splitlines() or ["sem mensagem"])[-1][:200]


INOFENSIVO = re.compile(r"Justification is highly|System full width|Non-justifiable|Drawing justifiable")


def avisos_verovio(arq):
    """O que o Verovio reclama ao desenhar o arquivo inteiro (cada linha é algo que ele não desenhou)."""
    codigo = ("import sys, verovio\nt = verovio.toolkit()\nok = t.loadFile(sys.argv[1])\n"
              "[t.renderToSVG(i + 1) for i in range(t.getPageCount())]\nsys.exit(0 if ok else 1)")
    r = subprocess.run([sys.executable, "-c", codigo, str(arq)], capture_output=True, text=True, errors="replace")
    return ([l for l in r.stderr.splitlines() if l.startswith("[") and not INOFENSIVO.search(l)]
            + (["o Verovio não abriu o arquivo"] if r.returncode else []))


def medir(x, destino, gabaritos):
    erros = {c: [] for c in CAMPOS}
    xmls = sorted((destino / f"{x['n']:02d}").glob("*.musicxml"),
                  key=lambda p: [int(n) for n in re.findall(r"\d+", p.stem)])
    partituras = ler_gabarito(gabaritos / f"{x['n']:02d}.jsonl.gz")
    for i in range(len(partituras)):
        if i >= len(xmls):
            erros["sem_saida"].append(f"partitura {i + 1} não convertida")
            continue
        lido = ler_xml(xmls[i])

        def onde(t, lido=lido, i=i):
            c = next((m.get("number") for a, b, m in lido["compasso"] if a <= t < b), "fim")
            return (f"p{i + 1} " if len(partituras) > 1 else "") + f"c{c} t={t}"
        for campo, lista in comparar(partituras[i], lido, onde).items():
            erros[campo] += lista
        erros["avisos"] += avisos_verovio(xmls[i])
    return erros


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--amostra", default="base", choices=["base", "final"])
    ap.add_argument("--pecas", help="números separados por vírgula")
    ap.add_argument("--campo", choices=CAMPOS)
    ap.add_argument("--por-peca", action="store_true")
    ap.add_argument("--sem-converter", action="store_true")
    ap.add_argument("-j", type=int, default=3)
    a = ap.parse_args()
    sufixo = "" if a.amostra == "base" else "-final"
    amostra = json.loads((AQUI / f"amostra{sufixo}.json").read_text(encoding="utf-8"))
    if a.pecas:
        quero = {int(n) for n in a.pecas.split(",")}
        amostra = [x for x in amostra if x["n"] in quero]
    destino = SAIDA.with_name(SAIDA.name + sufixo)
    faltam = [x["arq"] for x in amostra if not (RAIZ / x["arq"]).exists()]
    if faltam:
        sys.exit(f"faltam fontes em dados/: {faltam[:3]}... (veja docs/planos/correcoes/00-objetivo.md)")
    if not a.sem_converter:
        with ThreadPoolExecutor(a.j) as ex:
            for x, erro in zip(amostra, ex.map(lambda x: converter(x, destino), amostra)):
                if erro:
                    print(f"peça {x['n']:02d} não converteu: {erro}", file=sys.stderr)
    total = Counter()
    if a.por_peca:
        print("peca " + " ".join(CAMPOS))
    for x in amostra:
        erros = medir(x, destino, AQUI / f"gabarito{sufixo}")
        for c in CAMPOS:
            total[c] += len(erros[c])
        if a.por_peca:
            print(f"{x['n']:02d} " + " ".join(str(len(erros[c])) for c in CAMPOS))
        if a.campo:
            for e in erros[a.campo]:
                print(f"{x['n']:02d} {a.campo}: {e}")
    for c in CAMPOS:
        print(f"{c}={total[c]}")


if __name__ == "__main__":
    main()
