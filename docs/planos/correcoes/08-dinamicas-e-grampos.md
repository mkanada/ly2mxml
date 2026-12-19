# 08 - Dinâmicas e grampos

## Objetivo

Cada dinâmica e cada grampo (crescendo, diminuendo) aparece no instante em que foi impresso, mesmo sem nota ali.

## Antes de começar

- O passo 07 está pronto: `.venv/bin/python -m pytest -q testes/test_correcao_07.py` passa.
- `git diff --stat` não mostra nada: o passo anterior já teve o seu commit.

## Arquivos

- `conversor/direcoes.py` (criar)
- `conversor/montagem.py` (alterar)
- `conversor/notacao.py` (alterar)
- `testes/test_correcao_08.py` (criar)

## O que fazer

Este passo cria `conversor/direcoes.py`. A classe `Lugar` sabe em que ponto do XML cai cada instante da
peça. Se há uma nota da pauta começando ali, a `<direction>` entra antes dela. Se não há (um `s4\f`, ou
um grampo que acaba no meio de uma nota longa), ela vai para o fim do compasso, entre um `<backup>` e um
`<forward>` que levam o cursor até o instante e o trazem de volta.

As funções antigas `_dinamicas` e `_hairpins`, de `notacao.py`, saem.

O código exato está abaixo. Ele já foi testado nesta ordem, então não é preciso adaptar nada. Há um comando
que grava os arquivos novos e aplica os blocos `diff` deste documento:

```bash
.venv/bin/python docs/planos/correcoes/aplicar.py 8
```

Também pode ser feito à mão, com `Write` e `Edit`; o resultado tem de ser o mesmo. Depois leia o
`git diff` e confira que ele faz o que está descrito acima.

### `conversor/direcoes.py` (criar)

```python
"""Dinâmicas e grampos, postos no MusicXML pronto.

Cada símbolo impresso pelo LilyPond (linha `simbolo` da captura) vira uma `<direction>` no instante
exato dele, mesmo quando não há nota ali (um `s4\\f` ou um contexto `\\new Dynamics`).
"""
import re
from bisect import bisect_right
from fractions import Fraction

from .notacao import DINAMICAS

GLIFO = re.compile(r"\b(?:scripts|accidentals|noteheads|rests|flags|clefs|dots|pedal|timesig)\.[\w.]+")
TEXTOS = {"DynamicText", "DynamicTextSpanner"}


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
        elif s.nome in TEXTOS:
            _texto(lugar, s, pauta)


def _texto(lugar, s, pauta):
    texto = " ".join(GLIFO.sub(" ", s.texto).split())
    lado = {1: "above", -1: "below"}.get(s.lado, "below")
    d = _direcao(lugar, lado)
    if s.nome == "DynamicText" and texto in DINAMICAS:
        _el(_el(_el(d, "direction-type"), "dynamics"), texto)
    elif texto:
        _el(_el(d, "direction-type"), "words", texto, font_style="italic")
    if len(d):
        lugar.inserir(s.t, pauta, d)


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
```

### `conversor/montagem.py` (alterar)

```diff
diff --git a/conversor/montagem.py b/conversor/montagem.py
index 06cd611..152434c 100644
--- a/conversor/montagem.py
+++ b/conversor/montagem.py
@@ -16,7 +16,7 @@ from music21 import defaults
 from music21 import (bar, clef, duration, key, layout, metadata, meter, note, chord, pitch,
                      spanner, stream, tie)
 
-from . import impressao, notacao
+from . import direcoes, impressao, notacao
 from .eventos import Figura
 
 QUATRO = Fraction(4)
@@ -63,6 +63,8 @@ class Montagem:
     primeira_pauta: int = 0
     refs: dict = field(default_factory=dict)         # id(acorde) -> [(elemento, compasso, offset)]
     n_pautas: int = 1
+    medidas: list = field(default_factory=list)
+    pauta_xml: dict = field(default_factory=dict)    # pauta da captura -> número do <staff>
     quintas: dict = field(default_factory=dict)      # pauta (1, 2...) -> {índice do compasso: fifths}
     _avisados: set = field(default_factory=set)
 
@@ -381,6 +383,8 @@ def _construir(m: Montagem):
     camadas = _camadas([a for lista in por_pauta.values() for a in lista])
     m.primeira_pauta = ativas[0]
     m.n_pautas = len(ativas)
+    m.medidas = medidas
+    m.pauta_xml = {n: i for i, n in enumerate(ativas, 1)}
     numeros_voz = _atribuir_vozes(m, ativas, por_pauta, camadas)
 
     partes = {}
@@ -858,6 +862,7 @@ def _pos_processar(m, saida: Path):
     impressao.feixes(raiz, m.ps)
     impressao.tremolos(raiz, m.ps)
     impressao.armaduras(raiz, m.ps, m.n_pautas, m.quintas)
+    direcoes.aplicar(raiz, m.ps, m.medidas, m.pauta_xml)
     ET.indent(raiz, space="  ")
     saida.write_text(CABECALHO_XML + ET.tostring(raiz, encoding="unicode") + "\n",
                      encoding="utf-8")
```

### `conversor/notacao.py` (alterar)

```diff
diff --git a/conversor/notacao.py b/conversor/notacao.py
index 8462972..2f8ab81 100644
--- a/conversor/notacao.py
+++ b/conversor/notacao.py
@@ -7,7 +7,7 @@ um por pedaço do acorde (um acorde que atravessa a barra tem mais de um).
 """
 from fractions import Fraction
 
-from music21 import (articulations, duration, dynamics, expressions, metadata, spanner, tempo)
+from music21 import (articulations, duration, expressions, metadata, spanner, tempo)
 
 QUATRO = Fraction(4)
 
@@ -63,8 +63,6 @@ def aplicar(m, ps, parte, n_pauta, acordes, obj_de, medidas, compasso_de, primei
         lista.sort(key=lambda a: (a.t, a.g))
 
     _decoracoes(m, acordes, obj_de)
-    _dinamicas(m, ps, parte, n_pauta, por_voz, obj_de, medidas, compasso_de)
-    _hairpins(m, ps, parte, n_pauta, por_voz)
     _expressoes(m, ps, parte, n_pauta, por_voz)
     _pedais(m, ps, parte, n_pauta, por_voz)
     _ottavas(m, ps, parte, n_pauta, acordes)
@@ -116,22 +114,6 @@ def _marcas(ps, n_pauta, tipos):
     return [x for x in ps.marcas if x.tipo in tipos and x.pauta == n_pauta]
 
 
-def _dinamicas(m, ps, parte, n_pauta, por_voz, obj_de, medidas, compasso_de):
-    for x in _marcas(ps, n_pauta, {"dinamica"}):
-        texto = x.dados["texto"]
-        if texto not in DINAMICAS:
-            m.avisar_uma_vez(f"dinâmica {texto} ignorada")
-            continue
-        a = _acorde_em(por_voz, x.voz, x.t, x.g)
-        refs = m.refs.get(id(a)) if a is not None and a.t == x.t else None
-        if refs:
-            _, md, off = refs[0]
-        else:
-            md = compasso_de(x.t)
-            off = (x.t - md.t0) * QUATRO
-        obj_de[id(md)].insert(off, dynamics.Dynamic(texto))
-
-
 def _pares(marcas, chave=lambda x: x.voz):
     """Emparelha início e fim, por chave (a voz, em geral), na ordem do tempo."""
     abertas, pares = {}, []
@@ -144,15 +126,6 @@ def _pares(marcas, chave=lambda x: x.voz):
     return pares
 
 
-def _hairpins(m, ps, parte, n_pauta, por_voz):
-    for ini, fim in _pares(_marcas(ps, n_pauta, {"hairpin"})):
-        a, b = _acorde_em(por_voz, ini.voz, ini.t, ini.g), _acorde_em(por_voz, fim.voz, fim.t, fim.g)
-        if a is None or b is None or a is b or not m.refs.get(id(a)) or not m.refs.get(id(b)):
-            continue
-        cls = dynamics.Crescendo if ini.dados["forma"] == "cresc" else dynamics.Diminuendo
-        parte.insert(0, cls(m.refs[id(a)][0][0], m.refs[id(b)][0][0]))
-
-
 def _expressoes(m, ps, parte, n_pauta, por_voz):
     """Ligaduras de expressão (`(` `)`) e de frase (`\\(` `\\)`): ambas viram `Slur`."""
     marcas = _marcas(ps, n_pauta, {"expressao"})
```

### `testes/test_correcao_08.py` (criar)

```python
"""Correção 08: dinâmicas e grampos no instante em que foram impressos."""
from fractions import Fraction as F

import pytest

from conftest import piano, xml_de


def direcoes(raiz):
    """`[(instante em semibreves, pauta, tag, texto ou tipo)]` das `<direction>` da peça."""
    achadas, inicio = [], F(0)
    for c in raiz.iter("measure"):
        div = int(raiz.findtext(".//divisions")) * 4
        cursor = maior = F(0)
        for e in c:
            if e.tag == "direction":
                for tipo in e.findall("direction-type"):
                    x = tipo[0][0] if tipo[0].tag == "dynamics" else tipo[0]
                    achadas.append((inicio + cursor, e.findtext("staff"), tipo[0].tag,
                                    x.tag if tipo[0].tag == "dynamics" else x.get("type") or x.text))
            elif e.tag in ("note", "backup", "forward") and e.find("chord") is None and e.find("grace") is None:
                d = F(int(e.findtext("duration")), div)
                cursor += -d if e.tag == "backup" else d
                maior = max(maior, cursor)
        inicio += maior
    return achadas


@pytest.mark.lilypond
def test_dinamica_na_nota(tmp_path):
    raiz = xml_de(piano("c'2\\p d'\\sfz | c'1", "c1 | c1\\ff"), tmp_path)
    assert direcoes(raiz) == [(F(0), "1", "dynamics", "p"), (F(1, 2), "1", "dynamics", "sfz"),
                              (F(1), "2", "dynamics", "ff")]


@pytest.mark.lilypond
def test_dinamica_onde_nao_ha_nota(tmp_path):
    raiz = xml_de(piano("c'1", "c1", "\\new Dynamics { s4\\p s4 s4\\f s4 }"), tmp_path)
    assert sorted(direcoes(raiz)) == [(F(0), "1", "dynamics", "p"), (F(1, 2), "1", "dynamics", "f")]


@pytest.mark.lilypond
def test_grampo_termina_no_meio_da_nota(tmp_path):
    raiz = xml_de(piano("c'1", "c1", "\\new Dynamics { s4 s4\\< s4\\! s4\\p }"), tmp_path)
    assert sorted(direcoes(raiz)) == [(F(1, 4), "1", "wedge", "crescendo"), (F(1, 2), "1", "wedge", "stop"),
                                      (F(3, 4), "1", "dynamics", "p")]


@pytest.mark.lilypond
def test_cresc_por_extenso(tmp_path):
    raiz = xml_de(piano("\\crescTextCresc c'4\\< d' e' f'\\!", "c1"), tmp_path)
    assert direcoes(raiz) == [(F(0), "1", "words", "cresc.")]
```

## Armadilhas

- Não use `<offset>` para deslocar a `<direction>`: o leitor do app (Verovio) o ignora nos grampos e nos textos.
- O `<backup>` e o `<forward>` têm de se anular; senão o compasso fica comprido e tudo desanda.
- O fim de um grampo na barra pertence ao compasso que **termina** ali (`fim=True`).
- `MIDI` igual não prova nada aqui: dinâmica não altera as notas. Quem prova é a régua.

## Critérios

| # | Comando (na raiz do projeto) | Resultado esperado | Hoje |
|---|---|---|---|
| 1 | `.venv/bin/python -m pytest -q testes/test_correcao_08.py` | `4 passed`, nenhum `failed` nem `skipped` | falha: o arquivo de teste ainda não existe; com ele e sem a correção, 4 falham |
| 2 | `.venv/bin/python -m pytest -q` | `99 passed`, nenhum `failed` nem `skipped` | passa, com 95 testes |
| 3 | `.venv/bin/python docs/planos/correcoes/regua/conferir_regua.py 8` | a última linha é `REGUA DO PASSO 08: OK` | falha: `dinamicas=732` |

O critério 3 converte as 50 peças e demora cerca de 2 minutos.

## Efeito na régua

| Campo | Antes deste passo | Depois |
|---|---|---|
| `dinamicas` | 732 | 0 |
| `textos` | 548 | 425 |
| `avisos` | 8 | 9 |

- Sobe, e é o esperado: `avisos`. Um grampo da peça 44 começa e termina no mesmo ponto, e o leitor avisa que o ignora. Fica assim até o fim.
- Não pode piorar: todos os outros campos ficam **iguais** aos do passo anterior. A medida é determinística;
  qualquer diferença é desvio.

<details><summary>Régua completa esperada depois deste passo</summary>

```
sem_saida=0
notas=1
valores=18
pausas=42
formulas=3
quialteras=1764
acidentes=0
armaduras=0
claves=1
oitavas=26
hastes=1
tremolos=0
dinamicas=0
pedais=1409
repeticoes=4
ligaduras=511
sinais=106
dedos=177
textos=425
avisos=9
feixes=279
```

</details>
