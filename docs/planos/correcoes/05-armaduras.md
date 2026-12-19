# 05 - Armadura de cada pauta

## Objetivo

Quando só uma das pautas muda de armadura, ou quando as duas mudam para armaduras diferentes, cada pauta mostra a sua.

## Antes de começar

- O passo 04 está pronto: `.venv/bin/python -m pytest -q testes/test_correcao_04.py` passa.
- `git diff --stat` não mostra nada: o passo anterior já teve o seu commit.

## Arquivos

- `conversor/impressao.py` (alterar)
- `conversor/montagem.py` (alterar)
- `testes/test_correcao_05.py` (criar)

## O que fazer

Uma `<key>` sem `number` vale para todas as pautas. O music21 a grava assim, e a função atual
`_numerar_armaduras` tentava adivinhar a pauta pela nota seguinte. Agora a montagem anota em `m.quintas`
qual pauta mudou em qual compasso, e `impressao.armaduras` reescreve todas as `<key>` a partir disso. A
função antiga sai.

O código exato está abaixo. Ele já foi testado nesta ordem, então não é preciso adaptar nada. Há um comando
que grava os arquivos novos e aplica os blocos `diff` deste documento:

```bash
.venv/bin/python docs/planos/correcoes/aplicar.py 5
```

Também pode ser feito à mão, com `Write` e `Edit`; o resultado tem de ser o mesmo. Depois leia o
`git diff` e confira que ele faz o que está descrito acima.

### `conversor/impressao.py` (alterar)

```diff
diff --git a/conversor/impressao.py b/conversor/impressao.py
index cb38b84..e175a77 100644
--- a/conversor/impressao.py
+++ b/conversor/impressao.py
@@ -91,3 +91,30 @@ def feixes(raiz, ps):
                 else:
                     valor = "forward hook" if nivel <= dir_ else "backward hook"
                 _novo(nota, "beam", valor, number=str(nivel))
+
+
+def armaduras(raiz, ps, pautas, quintas):
+    """Armadura de cada pauta em todo compasso em que ela muda.
+
+    `quintas`: `{pauta: {compasso: nº de acidentes}}`, com a pauta contada a partir de 1.
+    """
+    for parte in raiz.iter("part"):
+        for indice, compasso in enumerate(parte.findall("measure")):
+            for at in compasso.findall("attributes"):
+                _tirar(at, "key")
+            novas = {s: q[indice] for s, q in quintas.items() if indice in q}
+            if not novas:
+                continue
+            at = compasso.find("attributes")
+            if at is None or list(compasso).index(at) > 0 and compasso[0].tag in ("note", "backup"):
+                at = compasso.makeelement("attributes", {})
+                compasso.insert(0, at)
+            iguais = len(novas) == pautas and len(set(novas.values())) == 1
+            posicao = 1 if at.find("divisions") is not None else 0
+            for s in ([None] if iguais else sorted(novas)):
+                k = at.makeelement("key", {} if s is None else {"number": str(s)})
+                f = k.makeelement("fifths", {})
+                f.text = str(next(iter(novas.values())) if s is None else novas[s])
+                k.append(f)
+                at.insert(posicao, k)
+                posicao += 1
```

### `conversor/montagem.py` (alterar)

```diff
diff --git a/conversor/montagem.py b/conversor/montagem.py
index 6e556d3..cc48adb 100644
--- a/conversor/montagem.py
+++ b/conversor/montagem.py
@@ -62,6 +62,8 @@ class Montagem:
     implicitos: list = field(default_factory=list)   # rótulos dos compassos que não contam
     primeira_pauta: int = 0
     refs: dict = field(default_factory=dict)         # id(acorde) -> [(elemento, compasso, offset)]
+    n_pautas: int = 1
+    quintas: dict = field(default_factory=dict)      # pauta (1, 2...) -> {índice do compasso: fifths}
     _avisados: set = field(default_factory=set)
 
     def avisar(self, texto):
@@ -378,6 +380,7 @@ def _construir(m: Montagem):
 
     camadas = _camadas([a for lista in por_pauta.values() for a in lista])
     m.primeira_pauta = ativas[0]
+    m.n_pautas = len(ativas)
     numeros_voz = _atribuir_vozes(m, ativas, por_pauta, camadas)
 
     partes = {}
@@ -427,7 +430,8 @@ def _montar_pauta(m, ps, parte, n_pauta, base_voz, acordes, numeros, camadas, me
             n = _fifths_mais_proximo(a)
             m.avisar(f"armadura não tradicional na pauta {n_pauta}: usada a de {n} acidentes")
         md = compasso_de(a.t)
-        _inserir_atributo(m, por_medida, medidas, md, a.t, key.KeySignature(n), "armadura")
+        i = _inserir_atributo(m, por_medida, medidas, md, a.t, key.KeySignature(n), "armadura")
+        m.quintas.setdefault((base_voz - 1) // VOZES_POR_PAUTA + 1, {})[i] = n
     for f in ps.formulas:
         md = compasso_de(f.t)
         ts = meter.TimeSignature(f"{f.num}/{f.den}")
@@ -630,6 +634,7 @@ def _inserir_atributo(m, por_medida, medidas, md, t, obj, nome):
             i += 1
             offset = 0
     por_medida[i].insert(offset, obj)
+    return i
 
 
 def _preencher_voz(m, voz, md, pedacos, quialteras):
@@ -848,37 +853,11 @@ def _pos_processar(m, saida: Path):
         for compasso in parte.findall("measure"):
             if compasso.get("number") in m.implicitos:
                 compasso.set("implicit", "yes")
-            _numerar_armaduras(compasso)
     impressao.acidentes(raiz, m.ps)
     impressao.hastes(raiz, m.ps)
     impressao.feixes(raiz, m.ps)
+    impressao.armaduras(raiz, m.ps, m.n_pautas, m.quintas)
     ET.indent(raiz, space="  ")
     saida.write_text(CABECALHO_XML + ET.tostring(raiz, encoding="unicode") + "\n",
                      encoding="utf-8")
 
-
-def _numerar_armaduras(compasso):
-    """Dá `number` à armadura (`<key>`) que o music21 deixa sem, pela pauta da nota seguinte.
-
-    Sem o número, a armadura valeria para todas as pautas da parte.
-    """
-    filhos = list(compasso)
-    for i, el in enumerate(filhos):
-        if el.tag != "attributes":
-            continue
-        chaves = [k for k in el.findall("key") if k.get("number") is None]
-        if not chaves or el.find("divisions") is not None:
-            continue          # as iniciais o music21 já numera quando as pautas diferem
-        staff = None
-        for seguinte in filhos[i + 1:]:
-            if seguinte.tag == "note":
-                staff = seguinte.findtext("staff")
-                break
-        if staff is None:
-            for anterior in reversed(filhos[:i]):
-                if anterior.tag == "note":
-                    staff = anterior.findtext("staff")
-                    break
-        if staff is not None:
-            for k in chaves:
-                k.set("number", staff)
```

### `testes/test_correcao_05.py` (criar)

```python
"""Correção 05: armadura de cada pauta."""
import pytest

from conftest import piano, xml_de


def armaduras(raiz):
    """`[(compasso, number, fifths)]`."""
    return [(i, k.get("number"), k.findtext("fifths")) for i, c in enumerate(raiz.iter("measure"), 1)
            for k in c.iter("key")]


@pytest.mark.lilypond
def test_muda_numa_pauta_so(tmp_path):
    raiz = xml_de(piano("\\key g \\major c'1 | \\key d \\major c'1", "\\key g \\major c1 | c1"), tmp_path)
    assert armaduras(raiz) == [(1, None, "1"), (2, "1", "2")]


@pytest.mark.lilypond
def test_armaduras_diferentes_desde_o_comeco(tmp_path):
    raiz = xml_de(piano("\\key g \\major c'1 | \\key c \\major c'1", "\\key f \\major c1 | \\key c \\major c1"),
                  tmp_path)
    assert armaduras(raiz) == [(1, "1", "1"), (1, "2", "-1"), (2, None, "0")]


@pytest.mark.lilypond
def test_armadura_no_comeco_do_compasso(tmp_path):
    raiz = xml_de(piano("c'1 | \\key g \\major c'1", "c1 | \\key d \\major c1"), tmp_path)
    segundo = list(raiz.iter("measure"))[1]
    assert segundo[0].tag == "attributes" and len(segundo[0].findall("key")) == 2
```

## Armadilhas

- Se todas as pautas mudam para a mesma armadura, sai uma `<key>` só, sem `number`.
- Dentro de `<attributes>`, a `<key>` vem depois de `<divisions>` e antes de `<time>`.
- A armadura tem de ficar no começo do compasso. Se o primeiro `<attributes>` só aparece depois de uma nota, é preciso criar outro no início.

## Critérios

| # | Comando (na raiz do projeto) | Resultado esperado | Hoje |
|---|---|---|---|
| 1 | `.venv/bin/python -m pytest -q testes/test_correcao_05.py` | `3 passed`, nenhum `failed` nem `skipped` | falha: o arquivo de teste ainda não existe; com ele e sem a correção, 2 falham, 1 passa |
| 2 | `.venv/bin/python -m pytest -q` | `87 passed`, nenhum `failed` nem `skipped` | passa, com 84 testes |
| 3 | `.venv/bin/python docs/planos/correcoes/regua/conferir_regua.py 5` | a última linha é `REGUA DO PASSO 05: OK` | falha: `armaduras=13` |

O critério 3 converte as 50 peças e demora cerca de 2 minutos.

## Efeito na régua

| Campo | Antes deste passo | Depois |
|---|---|---|
| `armaduras` | 13 | 0 |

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
armaduras=0
claves=1
oitavas=26
hastes=1
tremolos=162
dinamicas=732
pedais=1409
repeticoes=4
ligaduras=511
sinais=106
dedos=177
textos=548
avisos=8
feixes=279
```

</details>
