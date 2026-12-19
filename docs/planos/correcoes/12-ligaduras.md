# 12 - Ligaduras de expressão e de frase

## Objetivo

Cada ligadura começa e termina nas notas certas, mesmo quando há várias ao mesmo tempo, quando passa de uma pauta para outra ou quando envolve apojatura.

## Antes de começar

- O passo 11 está pronto: `.venv/bin/python -m pytest -q testes/test_correcao_11.py` passa.
- `git diff --stat` não mostra nada: o passo anterior já teve o seu commit.

## Arquivos

- `conversor/impressao.py` (alterar)
- `conversor/montagem.py` (alterar)
- `conversor/notacao.py` (alterar)
- `testes/test_correcao_12.py` (criar)

## O que fazer

O leitor pareia o começo e o fim de uma ligadura pelo atributo `number`. Hoje todas saem com o mesmo
número, e uma frase com ligaduras dentro vira um emaranhado. A função `ligaduras` usa as pontas impressas
(linhas `simbolo` de `Slur` e `PhrasingSlur`) e dá números diferentes às que ficam abertas juntas, tanto no
tempo quanto na **ordem do arquivo**: no MusicXML as duas pautas vêm uma depois da outra, e o leitor segue
a ordem do arquivo.

`montagem._ids` diz que notas foram escritas em cada instante. A função antiga `_expressoes` sai.

O código exato está abaixo. Ele já foi testado nesta ordem, então não é preciso adaptar nada. Há um comando
que grava os arquivos novos e aplica os blocos `diff` deste documento:

```bash
.venv/bin/python docs/planos/correcoes/aplicar.py 12
```

Também pode ser feito à mão, com `Write` e `Edit`; o resultado tem de ser o mesmo. Depois leia o
`git diff` e confira que ele faz o que está descrito acima.

### `conversor/impressao.py` (alterar)

```diff
diff --git a/conversor/impressao.py b/conversor/impressao.py
index 6d714c2..c259dca 100644
--- a/conversor/impressao.py
+++ b/conversor/impressao.py
@@ -182,3 +182,50 @@ def armaduras(raiz, ps, pautas, quintas):
                 k.append(f)
                 at.insert(posicao, k)
                 posicao += 1
+
+
+def ligaduras(raiz, ps, ids):
+    """Ligaduras de expressão e de frase, com as duas pontas que o LilyPond imprimiu.
+
+    `ids`: ver `montagem._ids`. As que ficam abertas ao mesmo tempo recebem números diferentes,
+    porque o leitor pareia começo e fim pelo número, na parte inteira.
+    """
+    notas = {n.get("id"): (i, n) for i, n in enumerate(raiz.iter("note")) if n.get("id")}
+
+    notas_da_voz = {}
+    for q, lista in ids.items():
+        for voz, _, nota, primeiro, ultimo in lista:
+            if nota:
+                notas_da_voz.setdefault(voz, []).append((q, (primeiro, ultimo)))
+
+    def ponta(s, t, g, ultimo):
+        candidatos = ids.get((t, g), [])
+        # A própria voz, depois a própria pauta; nota antes de pausa.
+        c = min(candidatos, default=None, key=lambda c: (not c[2], c[0] != s.voz, c[1] != s.pauta))
+        if c is None or not c[2]:
+            # Presa a uma pausa: o leitor não a desenha. Vai para a nota vizinha, dentro da ligadura.
+            dentro = [(q, i) for q, i in notas_da_voz.get(s.voz, []) if (s.t, s.g) <= q <= (s.fim, s.fimg)]
+            if not dentro:
+                return None
+            q, i = (max if ultimo else min)(dentro)
+            return notas.get(i[1 if ultimo else 0])
+        return notas.get(c[4 if ultimo else 3])
+
+    pares = []
+    for s in ps.simbolos:
+        if s.nome in ("Slur", "PhrasingSlur") and s.fim is not None:
+            ini, fim = ponta(s, s.t, s.g, False), ponta(s, s.fim, s.fimg, True)
+            if ini and fim and ini[0] != fim[0]:
+                pares.append((s.t, s.fim, ini, fim))
+    usados = []                         # (número, t0, t1, ordem0, ordem1)
+    for t0, t1, ini, fim in sorted(pares, key=lambda p: (p[0], p[1], p[2][0])):
+        o0, o1 = sorted((ini[0], fim[0]))
+        ocupados = {n for n, a0, a1, b0, b1 in usados
+                    if (a0 < t1 and t0 < a1) or (b0 <= o1 and o0 <= b1 and not (b1 == o0 or o1 == b0))}
+        n = next(k for k in range(1, 99) if k not in ocupados)
+        usados.append((n, t0, t1, o0, o1))
+        for (_, nota), tipo in ((fim, "stop"), (ini, "start")):
+            el = _notacoes(nota)
+            # O fim de uma ligadura vem antes do começo da seguinte, na mesma nota.
+            el.insert(0 if tipo == "stop" else len(el), el.makeelement("slur", {"type": tipo,
+                                                                               "number": str(n)}))
```

### `conversor/montagem.py` (alterar)

```diff
diff --git a/conversor/montagem.py b/conversor/montagem.py
index 850d319..d223f09 100644
--- a/conversor/montagem.py
+++ b/conversor/montagem.py
@@ -762,6 +762,7 @@ def _inserir_peca(m, voz, md, p, quialteras):
             # Pausa (ou pausa de compasso, um pedaço por compasso).
             elem = note.Rest()
             elem.duration = d
+            elem.id = f"r{len(m.refs)}.{j}"
             if a.compasso_inteiro:
                 elem.fullMeasure = True
         else:
@@ -827,6 +828,18 @@ def _divisoes(m, minimo):
     return d
 
 
+def _ids(m):
+    """`{(t, g): [(voz, pauta, é nota, id do primeiro pedaço, id do último)]}` do que foi escrito."""
+    ids = {}
+    for voz in m.ps.vozes.values():
+        for a in voz.acordes:
+            elementos = [r[0] for r in m.refs.get(id(a), [])]
+            if elementos:
+                nomes = [(e.notes[0] if hasattr(e, "notes") else e).id for e in (elementos[0], elementos[-1])]
+                ids.setdefault((a.t, a.g), []).append((a.voz, a.pauta, bool(a.alturas), *nomes))
+    return ids
+
+
 CABECALHO_XML = (
     '<?xml version="1.0" encoding="utf-8"?>\n'
     '<!DOCTYPE score-partwise  PUBLIC "-//Recordare//DTD MusicXML 4.0 Partwise//EN" '
@@ -864,6 +877,7 @@ def _pos_processar(m, saida: Path):
     impressao.armaduras(raiz, m.ps, m.n_pautas, m.quintas)
     impressao.dedilhado(raiz, m.ps, m.dedos_de)
     direcoes.aplicar(raiz, m.ps, m.medidas, m.pauta_xml)
+    impressao.ligaduras(raiz, m.ps, _ids(m))
     ET.indent(raiz, space="  ")
     saida.write_text(CABECALHO_XML + ET.tostring(raiz, encoding="unicode") + "\n",
                      encoding="utf-8")
```

### `conversor/notacao.py` (alterar)

```diff
diff --git a/conversor/notacao.py b/conversor/notacao.py
index 134b9a1..ec37d0f 100644
--- a/conversor/notacao.py
+++ b/conversor/notacao.py
@@ -63,7 +63,6 @@ def aplicar(m, ps, parte, n_pauta, acordes):
         lista.sort(key=lambda a: (a.t, a.g))
 
     _decoracoes(m, acordes)
-    _expressoes(m, ps, parte, n_pauta, por_voz)
     _pedais(m, ps, parte, n_pauta, por_voz)
     _ottavas(m, ps, parte, n_pauta, acordes)
 
@@ -120,21 +119,6 @@ def _pares(marcas, chave=lambda x: x.voz):
     return pares
 
 
-def _expressoes(m, ps, parte, n_pauta, por_voz):
-    """Ligaduras de expressão (`(` `)`) e de frase (`\\(` `\\)`): ambas viram `Slur`."""
-    marcas = _marcas(ps, n_pauta, {"expressao"})
-    for nome in ("slur", "frase"):
-        for ini, fim in _pares([x for x in marcas if x.dados["nome"] == nome]):
-            a, b = (_acorde_em(por_voz, ini.voz, ini.t, ini.g),
-                    _acorde_em(por_voz, fim.voz, fim.t, fim.g))
-            if a is None or b is None or not m.refs.get(id(a)) or not m.refs.get(id(b)):
-                continue
-            ini_elem, fim_elem = m.refs[id(a)][0][0], m.refs[id(b)][-1][0]
-            if ini_elem is fim_elem:
-                continue
-            parte.insert(0, spanner.Slur(ini_elem, fim_elem))
-
-
 def _pedais(m, ps, parte, n_pauta, por_voz):
     tipos = {"sustain": "sustain", "sostenuto": "sostenuto", "unacorda": "una-corda"}
     marcas = _marcas(ps, n_pauta, {"pedal"})
```

### `testes/test_correcao_12.py` (criar)

```python
"""Correção 12: ligaduras de expressão e de frase."""
import pytest

from conftest import piano, xml_de


def ligaduras(raiz):
    """`[(nota do começo, nota do fim)]`, pareadas pelo número, como o leitor faz."""
    abertas, pares = {}, []
    for n in raiz.iter("note"):
        for s in n.iter("slur"):
            if s.get("type") == "stop":
                pares.append((abertas.pop(s.get("number")), n.findtext("pitch/step")))
            else:
                assert s.get("number") not in abertas
                abertas[s.get("number")] = n.findtext("pitch/step")
    assert not abertas
    return sorted(pares)


@pytest.mark.lilypond
def test_frase_com_ligaduras_dentro(tmp_path):
    raiz = xml_de(piano("c'8\\( d'( e') f'( g') a' b'4\\)", "c4( d e f)"), tmp_path)
    assert ligaduras(raiz) == [("C", "B"), ("C", "F"), ("D", "E"), ("F", "G")]


@pytest.mark.lilypond
def test_uma_termina_onde_a_outra_comeca(tmp_path):
    raiz = xml_de(piano("c'4( d')( e') f'", "c1"), tmp_path)
    assert ligaduras(raiz) == [("C", "D"), ("D", "E")]


@pytest.mark.lilypond
def test_ligadura_que_termina_numa_pausa(tmp_path):
    raiz = xml_de(piano("c'4( d' e' r)", "c1"), tmp_path)
    assert ligaduras(raiz) == [("C", "E")]


@pytest.mark.lilypond
def test_apojatura_ligada(tmp_path):
    raiz = xml_de(piano("\\appoggiatura d'8 c'2 e'", "c1"), tmp_path)
    assert ligaduras(raiz) == [("D", "C")]


@pytest.mark.lilypond
def test_ligadura_escondida_nao_sai(tmp_path):
    raiz = xml_de(piano("\\omit Slur c'4( d') e'2", "c1"), tmp_path)
    assert ligaduras(raiz) == []
```

## Armadilhas

- Na mesma nota, o fim de uma ligadura vem **antes** do começo da seguinte.
- Ligadura presa a uma pausa não é desenhada pelo leitor. Ela vai para a nota vizinha, do lado de dentro.
- A pausa também precisa de `id` (`rN.J`), para ser reconhecida como ponta.

## Critérios

| # | Comando (na raiz do projeto) | Resultado esperado | Hoje |
|---|---|---|---|
| 1 | `.venv/bin/python -m pytest -q testes/test_correcao_12.py` | `5 passed`, nenhum `failed` nem `skipped` | falha: o arquivo de teste ainda não existe; com ele e sem a correção, 2 falham, 3 passam |
| 2 | `.venv/bin/python -m pytest -q` | `118 passed`, nenhum `failed` nem `skipped` | passa, com 113 testes |
| 3 | `.venv/bin/python docs/planos/correcoes/regua/conferir_regua.py 12` | a última linha é `REGUA DO PASSO 12: OK` | falha: `ligaduras=511` |

O critério 3 converte as 50 peças e demora cerca de 2 minutos.

## Efeito na régua

| Campo | Antes deste passo | Depois |
|---|---|---|
| `ligaduras` | 511 | 2 |
| `avisos` | 9 | 2 |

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
ligaduras=2
sinais=0
dedos=0
textos=0
avisos=2
feixes=279
```

</details>
