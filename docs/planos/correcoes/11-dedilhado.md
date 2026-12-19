# 11 - Dedilhado

## Objetivo

Cada número de dedo fica na nota em que foi escrito, e nenhum se perde.

## Antes de começar

- O passo 10 está pronto: `.venv/bin/python -m pytest -q testes/test_correcao_10.py` passa.
- `git diff --stat` não mostra nada: o passo anterior já teve o seu commit.

## Arquivos

- `conversor/eventos.py` (alterar)
- `conversor/impressao.py` (alterar)
- `conversor/montagem.py` (alterar)
- `conversor/notacao.py` (alterar)
- `testes/test_correcao_11.py` (criar)
- `testes/test_notacao.py` (alterar)

## O que fazer

Hoje cada acorde guarda um dedo só, e o último escrito apaga os outros. O dedilhado tem duas formas:

- dentro do acorde (`<c-1 e-3>`): pertence à nota. Vem na linha `nota`, no campo `dedos`, desde o passo 07;
- depois do acorde (`<c e>-4-2`): pertence ao acorde inteiro e vai para a primeira nota dele.

O teste antigo `test_leitura_das_linhas_de_notacao` verifica o campo `dedo`, que vira a lista `dedos`.
A mudança dele está descrita aqui e é a única permitida em teste antigo.

O código exato está abaixo. Ele já foi testado nesta ordem, então não é preciso adaptar nada. Há um comando
que grava os arquivos novos e aplica os blocos `diff` deste documento:

```bash
.venv/bin/python docs/planos/correcoes/aplicar.py 11
```

Também pode ser feito à mão, com `Write` e `Edit`; o resultado tem de ser o mesmo. Depois leia o
`git diff` e confira que ele faz o que está descrito acima.

### `conversor/eventos.py` (alterar)

```diff
diff --git a/conversor/eventos.py b/conversor/eventos.py
index 2c2a53d..90cb3b1 100644
--- a/conversor/eventos.py
+++ b/conversor/eventos.py
@@ -86,7 +86,7 @@ class Acorde:
     barra: bool = False              # apojatura cortada
     compasso_inteiro: bool = False   # pausa de compasso (R)
     art: list[str] = field(default_factory=list)       # articulações e ornamentos (passo 18)
-    dedo: int | None = None                            # dedilhado
+    dedos: list[str] = field(default_factory=list)     # dedilhado do acorde, fora das notas
     textos: list[str] = field(default_factory=list)    # `^"texto"`
 
     @property
@@ -209,6 +209,7 @@ class Partitura:
     estilos_formula: dict[int, list[tuple]] = field(default_factory=dict)  # pauta -> [(t, estilo)]
     metadados: dict = field(default_factory=dict)
     cabecas: dict[int, Cabeca] = field(default_factory=dict)   # número da nota -> impressão
+    dedos: dict[int, list] = field(default_factory=dict)       # número da nota -> dedilhado
     simbolos: list[Simbolo] = field(default_factory=list)
 
 
@@ -338,6 +339,8 @@ def ler_linhas(linhas) -> list[Partitura]:
 
     for p, ps in partituras.items():
         for e in notas.get(p, []):
+            if e.get("dedos"):
+                ps.dedos[e["n"]] = e["dedos"]
             if e.get("n") in ps.cabecas:
                 ps.cabecas[e["n"]].fig = e["fig"]
         _montar_acordes(ps, notas.get(p, []))
@@ -418,7 +421,7 @@ def _decorar(ps, linhas):
             if e["nome"] not in alvo.art:
                 alvo.art.append(e["nome"])
         elif e["tipo"] == "dedo":
-            alvo.dedo = int(e["digito"])
+            alvo.dedos.append(str(e["digito"]))
         else:
             alvo.textos.append(e["texto"])
 
```

### `conversor/impressao.py` (alterar)

```diff
diff --git a/conversor/impressao.py b/conversor/impressao.py
index 90e963f..6d714c2 100644
--- a/conversor/impressao.py
+++ b/conversor/impressao.py
@@ -142,6 +142,21 @@ def tremolos(raiz, ps):
                 el.append(t)
 
 
+def dedilhado(raiz, ps, soltos):
+    """Cada dedo na nota dele. `soltos`: dedos escritos no acorde inteiro (`<c e>-4-2`), pelo número
+    da primeira nota; vão para a primeira nota do acorde."""
+    for nota in raiz.iter("note"):
+        _, primeira = _cabeca_de(nota, ps)
+        if not primeira:
+            continue
+        n = int(nota.get("id")[1:])
+        for dedo in ps.dedos.get(n, []) + soltos.get(n, []):
+            tec = _notacoes(nota, "technical")
+            f = tec.makeelement("fingering", {})
+            f.text = str(dedo)
+            tec.append(f)
+
+
 def armaduras(raiz, ps, pautas, quintas):
     """Armadura de cada pauta em todo compasso em que ela muda.
 
```

### `conversor/montagem.py` (alterar)

```diff
diff --git a/conversor/montagem.py b/conversor/montagem.py
index 10798a4..850d319 100644
--- a/conversor/montagem.py
+++ b/conversor/montagem.py
@@ -64,6 +64,7 @@ class Montagem:
     n_pautas: int = 1
     medidas: list = field(default_factory=list)
     pauta_xml: dict = field(default_factory=dict)    # pauta da captura -> número do <staff>
+    dedos_de: dict = field(default_factory=dict)     # nº da 1ª nota do acorde -> dedilhado solto
     quintas: dict = field(default_factory=dict)      # pauta (1, 2...) -> {índice do compasso: fifths}
     _avisados: set = field(default_factory=set)
 
@@ -383,6 +384,8 @@ def _construir(m: Montagem):
     m.n_pautas = len(ativas)
     m.medidas = medidas
     m.pauta_xml = {n: i for i, n in enumerate(ativas, 1)}
+    m.dedos_de = {a.alturas[0].n: a.dedos for lista in por_pauta.values() for a in lista
+                  if a.dedos and a.alturas}
     numeros_voz = _atribuir_vozes(m, ativas, por_pauta, camadas)
 
     partes = {}
@@ -859,6 +862,7 @@ def _pos_processar(m, saida: Path):
     impressao.feixes(raiz, m.ps)
     impressao.tremolos(raiz, m.ps)
     impressao.armaduras(raiz, m.ps, m.n_pautas, m.quintas)
+    impressao.dedilhado(raiz, m.ps, m.dedos_de)
     direcoes.aplicar(raiz, m.ps, m.medidas, m.pauta_xml)
     ET.indent(raiz, space="  ")
     saida.write_text(CABECALHO_XML + ET.tostring(raiz, encoding="unicode") + "\n",
```

### `conversor/notacao.py` (alterar)

```diff
diff --git a/conversor/notacao.py b/conversor/notacao.py
index f6cd883..134b9a1 100644
--- a/conversor/notacao.py
+++ b/conversor/notacao.py
@@ -69,12 +69,12 @@ def aplicar(m, ps, parte, n_pauta, acordes):
 
 
 # ---------------------------------------------------------------------------
-# Em cada acorde: articulações, ornamentos e dedilhado
+# Em cada acorde: articulações e ornamentos
 # ---------------------------------------------------------------------------
 
 def _decoracoes(m, acordes):
     for a in acordes:
-        if not (a.art or a.dedo):
+        if not a.art:
             continue
         refs = m.refs.get(id(a))
         if not refs:
@@ -93,8 +93,6 @@ def _decoracoes(m, acordes):
                 elem.expressions.append(orn)
             else:
                 m.avisar_uma_vez(f"articulação {nome} ignorada")
-        if a.dedo is not None:
-            elem.articulations.append(articulations.Fingering(a.dedo))
 
 
 # ---------------------------------------------------------------------------
```

### `testes/test_correcao_11.py` (criar)

```python
"""Correção 11: dedilhado na nota certa."""
import pytest

from conftest import piano, xml_de


def dedos(raiz):
    return [(n.findtext("pitch/step"), [f.text for f in n.iter("fingering")]) for n in raiz.iter("note")
            if n.find("notations/technical/fingering") is not None]


@pytest.mark.lilypond
def test_dedo_dentro_do_acorde(tmp_path):
    raiz = xml_de(piano("<c'-1 e'-3 g'-5>1", "c1"), tmp_path)
    assert dedos(raiz) == [("C", ["1"]), ("E", ["3"]), ("G", ["5"])]


@pytest.mark.lilypond
def test_dois_dedos_no_acorde_inteiro(tmp_path):
    raiz = xml_de(piano("<c' e'>1-4-2", "c1"), tmp_path)
    (_, achados), = dedos(raiz)
    assert sorted(achados) == ["2", "4"]


@pytest.mark.lilypond
def test_troca_de_dedo(tmp_path):
    raiz = xml_de(piano("c'2-1-2 d'-3", "c1"), tmp_path)
    assert [(n, sorted(d)) for n, d in dedos(raiz)] == [("C", ["1", "2"]), ("D", ["3"])]
```

### `testes/test_notacao.py` (alterar)

```diff
diff --git a/testes/test_notacao.py b/testes/test_notacao.py
index ab444de..1e2e3c0 100644
--- a/testes/test_notacao.py
+++ b/testes/test_notacao.py
@@ -109,6 +109,6 @@ def test_leitura_das_linhas_de_notacao(tmp_path):
     caminho.write_text("\n".join(json.dumps(l) for l in linhas), encoding="utf-8")
     p = eventos.ler(caminho)[0]
     a = p.vozes[1].acordes[0]
-    assert (a.art, a.dedo, a.textos) == (["staccato"], 3, ["dolce"])
+    assert (a.art, a.dedos, a.textos) == (["staccato"], ["3"], ["dolce"])
     assert p.marcas[0].tipo == "dinamica" and p.marcas[0].dados["texto"] == "mf"
     assert p.andamentos[0]["bpm"] == 90 and p.metadados == {"title": "T"}
```

## Armadilhas

- O dedo é texto, e não número: há peças com "1-2" ou "5/4".

## Critérios

| # | Comando (na raiz do projeto) | Resultado esperado | Hoje |
|---|---|---|---|
| 1 | `.venv/bin/python -m pytest -q testes/test_correcao_11.py` | `3 passed`, nenhum `failed` nem `skipped` | falha: o arquivo de teste ainda não existe; com ele e sem a correção, 3 falham |
| 2 | `.venv/bin/python -m pytest -q` | `113 passed`, nenhum `failed` nem `skipped` | passa, com 110 testes |
| 3 | `.venv/bin/python docs/planos/correcoes/regua/conferir_regua.py 11` | a última linha é `REGUA DO PASSO 11: OK` | falha: `dedos=177` |

O critério 3 converte as 50 peças e demora cerca de 2 minutos.

## Efeito na régua

| Campo | Antes deste passo | Depois |
|---|---|---|
| `dedos` | 177 | 0 |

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
sinais=0
dedos=0
textos=0
avisos=9
feixes=279
```

</details>
