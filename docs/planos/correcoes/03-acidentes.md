# 03 - Só os acidentes impressos

## Objetivo

O MusicXML passa a ter acidente exatamente nas notas em que o LilyPond o imprimiu, inclusive os de cautela entre parênteses.

## Antes de começar

- O passo 02 está pronto: `.venv/bin/python -m pytest -q testes/test_correcao_02.py` passa.
- `git diff --stat` não mostra nada: o passo anterior já teve o seu commit.

## Arquivos

- `conversor/impressao.py` (criar)
- `conversor/montagem.py` (alterar)
- `testes/test_correcao_03.py` (criar)

## O que fazer

O music21 decide os acidentes sozinho (`makeAccidentals`) e erra quando há várias vozes, mudança de
clave ou convenção diferente. Este passo tira essa chamada e cria `conversor/impressao.py`, um módulo que
mexe no XML **pronto**, e não nos objetos do music21. Cada `<note>` leva `id="nN"`, em que N é o número da
nota na captura, e assim a função `acidentes` acha a linha `cabeca` dela.

`_divisoes` corrige outro defeito: numa quiáltera de 13, por exemplo, o tempo não cabia em número inteiro
de divisões, e o arredondamento deslocava o resto do compasso. É daqui que vem a grande queda de `notas`,
`claves`, `sinais` e `pausas`: em algumas peças longas, um único arredondamento tirava do lugar tudo o que
vinha depois.

O código exato está abaixo. Ele já foi testado nesta ordem, então não é preciso adaptar nada. Há um comando
que grava os arquivos novos e aplica os blocos `diff` deste documento:

```bash
.venv/bin/python docs/planos/correcoes/aplicar.py 3
```

Também pode ser feito à mão, com `Write` e `Edit`; o resultado tem de ser o mesmo. Depois leia o
`git diff` e confira que ele faz o que está descrito acima.

### `conversor/impressao.py` (criar)

```python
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
```

### `conversor/montagem.py` (alterar)

```diff
diff --git a/conversor/montagem.py b/conversor/montagem.py
index 0db8794..0e45c0f 100644
--- a/conversor/montagem.py
+++ b/conversor/montagem.py
@@ -9,12 +9,14 @@ import xml.etree.ElementTree as ET
 from bisect import bisect_right
 from dataclasses import dataclass, field
 from fractions import Fraction
+from math import lcm
 from pathlib import Path
 
+from music21 import defaults
 from music21 import (bar, clef, duration, key, layout, metadata, meter, note, chord, pitch,
                      spanner, stream, tie)
 
-from . import notacao
+from . import impressao, notacao
 from .eventos import Figura
 
 QUATRO = Fraction(4)
@@ -706,11 +708,12 @@ def _durs_da_peca(p, ql, quialtera):
     return _duracoes(ql)
 
 
-def _criar_elemento(a, d, interno_ant, interno_prox, inicio, fim):
+def _criar_elemento(a, d, interno_ant, interno_prox, inicio, fim, parte=0):
     """Nota ou acorde com a duração `d`.
 
     `interno_ant`/`interno_prox`: o pedaço continua o anterior / tem outro depois dele (corte na
     barra). `inicio`/`fim`: é o primeiro/último pedaço do acorde, onde valem `lig_chega`/`lig`.
+    `parte`: 0 no primeiro pedaço, 1 no seguinte...; vai no `id` da nota.
     """
     objs = []
     for h, lig, chega in zip(a.alturas, a.lig, a.lig_chega):
@@ -718,6 +721,7 @@ def _criar_elemento(a, d, interno_ant, interno_prox, inicio, fim):
         prox = interno_prox or (fim and lig)
         n = note.Note()
         n.pitch = _pitch(h)
+        n.id = f"n{h.n}" + (f".{parte}" if parte else "")
         if ant and prox:
             n.tie = tie.Tie("continue")
         elif prox:
@@ -754,7 +758,8 @@ def _inserir_peca(m, voz, md, p, quialteras):
         else:
             elem = _criar_elemento(a, d, (not p.primeiro) or j > 0,
                                    (not p.ultimo) or j < len(durs) - 1,
-                                   p.primeiro and j == 0, p.ultimo and j == len(durs) - 1)
+                                   p.primeiro and j == 0, p.ultimo and j == len(durs) - 1,
+                                   len(m.refs.get(id(a), [])))
         voz.insert(off, elem)
         m.refs.setdefault(id(a), []).append((elem, md, off))
         off += d.quarterLength
@@ -799,11 +804,25 @@ def _gravar(m, sc, saida: Path):
             except Exception as erro:       # compasso estourado ou fórmula ausente
                 m.avisar(f"feixes não calculados no compasso {md.number}: "
                          f"{type(erro).__name__}: {erro}")
-        parte.makeAccidentals(inPlace=True)
-    sc.write("musicxml", fp=str(saida), makeNotation=False)
+    antes = defaults.divisionsPerQuarter
+    defaults.divisionsPerQuarter = _divisoes(m, antes)
+    try:
+        sc.write("musicxml", fp=str(saida), makeNotation=False)
+    finally:
+        defaults.divisionsPerQuarter = antes
     _pos_processar(m, saida)
 
 
+def _divisoes(m, minimo):
+    """Divisões da semínima em que todo instante da peça é inteiro (uma quiáltera de 13 não cabe
+    nas 10080 do music21, e o arredondamento desloca tudo o que vem depois)."""
+    d = minimo
+    for voz in m.ps.vozes.values():
+        for a in voz.acordes:
+            d = lcm(d, (a.t * QUATRO).denominator, (a.fim * QUATRO).denominator)
+    return d
+
+
 CABECALHO_XML = (
     '<?xml version="1.0" encoding="utf-8"?>\n'
     '<!DOCTYPE score-partwise  PUBLIC "-//Recordare//DTD MusicXML 4.0 Partwise//EN" '
@@ -835,6 +854,7 @@ def _pos_processar(m, saida: Path):
             if compasso.get("number") in m.implicitos:
                 compasso.set("implicit", "yes")
             _numerar_armaduras(compasso)
+    impressao.acidentes(raiz, m.ps)
     ET.indent(raiz, space="  ")
     saida.write_text(CABECALHO_XML + ET.tostring(raiz, encoding="unicode") + "\n",
                      encoding="utf-8")
```

### `testes/test_correcao_03.py` (criar)

```python
"""Correção 03: só os acidentes que o LilyPond imprimiu."""
import pytest

from conftest import piano, xml_de


def acidentes(raiz):
    return [n.findtext("accidental") for n in raiz.iter("note") if n.find("pitch") is not None]


@pytest.mark.lilypond
def test_acidente_so_onde_foi_impresso(tmp_path):
    raiz = xml_de("\\score { \\new Staff { \\key g \\major fis'4 f' f' fis' | fis'1 } \\layout { } }\n",
                  tmp_path)
    assert acidentes(raiz) == [None, "natural", None, "sharp", None]


@pytest.mark.lilypond
def test_acidente_de_cautela_entre_parenteses(tmp_path):
    raiz = xml_de("\\score { \\new Staff { cis'2 cis'? | c'1 } \\layout { } }\n", tmp_path)
    assert acidentes(raiz) == ["sharp", "sharp", None]
    assert [a.get("parentheses") for a in raiz.iter("accidental")] == [None, "yes"]


@pytest.mark.lilypond
def test_nota_ligada_na_outra_linha_nao_repete_o_acidente(tmp_path):
    raiz = xml_de(piano("cis'1~ | cis'1", "c1 | c1"), tmp_path)
    assert acidentes(raiz).count("sharp") == 1


@pytest.mark.lilypond
def test_quialtera_de_13_nao_arredonda(tmp_path):
    raiz = xml_de("\\score { \\new Staff { \\tuplet 13/8 { \\repeat unfold 13 c'32 } c'4 r2 } "
                  "\\layout { } }\n", tmp_path)
    divisoes = int(raiz.findtext(".//divisions"))
    duracoes = [int(d.text) for d in raiz.iter("duration")]
    assert divisoes % 13 == 0 and sum(duracoes) == 4 * divisoes
```

## Armadilhas

- Uma nota partida na barra vira duas `<note>`: a primeira tem `id="n7"` e a continuação `id="n7.1"`. Só a primeira leva acidente.
- A ordem dos filhos de `<note>` é fixa no MusicXML. Use sempre `_novo`, que põe o elemento no lugar certo; `append` quebra o arquivo.
- `defaults.divisionsPerQuarter` é global no music21. O `finally` devolve o valor antigo, senão uma peça altera a seguinte.

## Critérios

| # | Comando (na raiz do projeto) | Resultado esperado | Hoje |
|---|---|---|---|
| 1 | `.venv/bin/python -m pytest -q testes/test_correcao_03.py` | `4 passed`, nenhum `failed` nem `skipped` | falha: o arquivo de teste ainda não existe; com ele e sem a correção, 2 falham, 2 passam |
| 2 | `.venv/bin/python -m pytest -q` | `81 passed`, nenhum `failed` nem `skipped` | passa, com 77 testes |
| 3 | `.venv/bin/python docs/planos/correcoes/regua/conferir_regua.py 3` | a última linha é `REGUA DO PASSO 03: OK` | falha: `notas=9219`, `acidentes=2982`, `claves=81` |

O critério 3 converte as 50 peças e demora cerca de 2 minutos.

## Efeito na régua

| Campo | Antes deste passo | Depois |
|---|---|---|
| `notas` | 9219 | 1 |
| `valores` | 31 | 50 |
| `pausas` | 492 | 42 |
| `quialteras` | 1816 | 1764 |
| `acidentes` | 2982 | 0 |
| `claves` | 81 | 1 |
| `oitavas` | 148 | 26 |
| `hastes` | 54996 | 58850 |
| `dinamicas` | 800 | 732 |
| `pedais` | 1435 | 1409 |
| `ligaduras` | 997 | 511 |
| `sinais` | 906 | 106 |
| `textos` | 622 | 548 |
| `avisos` | 10 | 8 |
| `feixes` | 7095 | 6761 |

- Sobe, e é o esperado: `valores`, `hastes`. Notas que antes estavam fora do lugar contavam só em `notas`; agora estão no lugar e passam a ser comparadas também na figura e na haste.
- Não pode piorar: todos os outros campos ficam **iguais** aos do passo anterior. A medida é determinística;
  qualquer diferença é desvio.

<details><summary>Régua completa esperada depois deste passo</summary>

```
sem_saida=0
notas=1
valores=50
pausas=42
formulas=3
quialteras=1764
acidentes=0
armaduras=13
claves=1
oitavas=26
hastes=58850
tremolos=162
dinamicas=732
pedais=1409
repeticoes=4
ligaduras=511
sinais=106
dedos=177
textos=548
avisos=8
feixes=6761
```

</details>
