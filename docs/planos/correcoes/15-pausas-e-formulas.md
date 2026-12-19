# 15 - Pausas e fórmulas de compasso

## Objetivo

Pausas escondidas ficam escondidas, pausas repetidas viram uma, `r2.` não vira pausa de compasso inteiro, e a fórmula de compasso aparece onde foi impressa.

## Antes de começar

- O passo 14 está pronto: `.venv/bin/python -m pytest -q testes/test_correcao_14.py` passa.
- `git diff --stat` não mostra nada: o passo anterior já teve o seu commit.

## Arquivos

- `conversor/eventos.py` (alterar)
- `conversor/impressao.py` (alterar)
- `conversor/montagem.py` (alterar)
- `testes/test_correcao_15.py` (criar)

## O que fazer

- `r2.` num 3/4 enche o compasso, e o music21 a desenha como pausa de compasso. Só `R2.` é pausa de compasso
  (`fullMeasure = a.compasso_inteiro`, que com `False` impede o palpite dele).
- `<< { r8 } { r8 } >>` gera duas pausas iguais na mesma voz; o LilyPond desenha uma.
- A pausa escondida (`\omit Rest`) tem de existir, para o tempo fechar, mas com `print-object="no"`.
- A fórmula de compasso escondida na partitura também fica no XML com `print-object="no"`: sem ela o leitor
  não sabe o tamanho do compasso.

O código exato está abaixo. Ele já foi testado nesta ordem, então não é preciso adaptar nada. Há um comando
que grava os arquivos novos e aplica os blocos `diff` deste documento:

```bash
.venv/bin/python docs/planos/correcoes/aplicar.py 15
```

Também pode ser feito à mão, com `Write` e `Edit`; o resultado tem de ser o mesmo. Depois leia o
`git diff` e confira que ele faz o que está descrito acima.

### `conversor/eventos.py` (alterar)

```diff
diff --git a/conversor/eventos.py b/conversor/eventos.py
index 90cb3b1..f75a6e1 100644
--- a/conversor/eventos.py
+++ b/conversor/eventos.py
@@ -376,6 +376,14 @@ def _montar_acordes(ps, linhas):
             ps.vozes[e["voz"]].acordes.append(Acorde(
                 e["voz"], e["pauta"], _fr(e["t"]), _fr(e["g"]), e["c"], _fr(e["pos"]), figura,
                 compasso_inteiro=(e["tipo"] == "pausa-compasso")))
+    # Duas pausas iguais na mesma voz (`<< { r8 } { r8 } >>`): o LilyPond desenha uma só.
+    for voz in ps.vozes.values():
+        vistas = set()
+        for a in list(voz.acordes):
+            chave = (a.t, a.g, a.figura.dur, a.pauta)
+            if chave in vistas:
+                voz.acordes.remove(a)
+            vistas.add(chave)
     for (voz, t, g), es in grupos.items():
         por_figura = defaultdict(list)
         for e in es:
```

### `conversor/impressao.py` (alterar)

```diff
diff --git a/conversor/impressao.py b/conversor/impressao.py
index bdae64f..b20989a 100644
--- a/conversor/impressao.py
+++ b/conversor/impressao.py
@@ -5,6 +5,7 @@ colcheia, trêmulo, armadura por pauta, número de ligadura) é posto aqui, dire
 Cada `<note>` sai da montagem com `id="nN"`, em que N é o número da nota na captura; a
 continuação de uma nota partida na barra sai com `id="nN.K"`.
 """
+import copy
 import re
 
 # Ordem dos filhos de `<note>` no MusicXML 4.0.
@@ -202,6 +203,38 @@ def quialteras(raiz, ps, grupos):
         escrever(grupo, visiveis[chave[:2]] if maior.get(chave) == k else None)
 
 
+def pausas(raiz, ps, ids):
+    """Esconde as pausas que o LilyPond não desenhou. `ids`: ver `montagem._ids`."""
+    escondidas = {c[3] for s in ps.simbolos if s.nome == "Rest" for c in ids.get((s.t, s.g), [])
+                  if c[0] == s.voz and not c[2]}
+    for nota in raiz.iter("note"):
+        if nota.get("id") in escondidas:
+            nota.set("print-object", "no")
+
+
+def formulas(raiz, ps, medidas):
+    """A fórmula de compasso aparece onde foi impressa; a escondida fica, com `print-object="no"`."""
+    impressas = {s.t for s in ps.simbolos if s.nome == "TimeSignature"}
+    for parte in raiz.iter("part"):
+        ultima = None
+        for compasso, md in zip(parte.findall("measure"), medidas):
+            aqui = compasso.findall("attributes/time")
+            if aqui:
+                ultima = aqui[0]
+            elif ultima is not None and md.t0 in impressas:
+                at = compasso.find("attributes")        # repetida de propósito na partitura
+                if at is None:
+                    at = compasso.makeelement("attributes", {})
+                    compasso.insert(0, at)
+                nova = copy.deepcopy(ultima)
+                at.insert(sum(e.tag in ("divisions", "key") for e in at), nova)
+                aqui = [nova]
+            for el in aqui:
+                el.attrib.pop("print-object", None)
+                if md.t0 not in impressas:
+                    el.set("print-object", "no")
+
+
 def dedilhado(raiz, ps, soltos):
     """Cada dedo na nota dele. `soltos`: dedos escritos no acorde inteiro (`<c e>-4-2`), pelo número
     da primeira nota; vão para a primeira nota do acorde."""
```

### `conversor/montagem.py` (alterar)

```diff
diff --git a/conversor/montagem.py b/conversor/montagem.py
index 4b8285c..72b210d 100644
--- a/conversor/montagem.py
+++ b/conversor/montagem.py
@@ -784,8 +784,8 @@ def _inserir_peca(m, voz, md, p, quialteras):
             elem = note.Rest()
             elem.duration = d
             elem.id = f"r{len(m.refs)}.{j}"
-            if a.compasso_inteiro:
-                elem.fullMeasure = True
+            # `r2.` num 3/4 enche o compasso, mas foi impressa como mínima pontuada.
+            elem.fullMeasure = a.compasso_inteiro
         else:
             elem = _criar_elemento(a, d, (not p.primeiro) or j > 0,
                                    (not p.ultimo) or j < len(durs) - 1,
@@ -904,6 +904,8 @@ def _pos_processar(m, saida: Path):
     impressao.feixes(raiz, m.ps)
     impressao.tremolos(raiz, m.ps)
     impressao.quialteras(raiz, m.ps, _grupos(m))
+    impressao.pausas(raiz, m.ps, _ids(m))
+    impressao.formulas(raiz, m.ps, m.medidas)
     impressao.armaduras(raiz, m.ps, m.n_pautas, m.quintas)
     impressao.dedilhado(raiz, m.ps, m.dedos_de)
     direcoes.aplicar(raiz, m.ps, m.medidas, m.pauta_xml)
```

### `testes/test_correcao_15.py` (criar)

```python
"""Correção 15: pausas e fórmulas de compasso."""
import pytest

from conftest import piano, xml_de


def pausas(raiz, pauta="1"):
    return [(n.findtext("type"), n.find("rest").get("measure"), n.get("print-object"))
            for n in raiz.iter("note") if n.find("rest") is not None and n.findtext("staff") == pauta]


@pytest.mark.lilypond
def test_minima_pontuada_nao_e_pausa_de_compasso(tmp_path):
    raiz = xml_de(piano("\\time 3/4 r2. | R2.", "c2. | c2."), tmp_path)
    assert [(p[0], p[1]) for p in pausas(raiz)][0] == ("half", None)
    assert pausas(raiz)[1][1] == "yes"


@pytest.mark.lilypond
def test_pausas_iguais_viram_uma(tmp_path):
    raiz = xml_de(piano("c'1 | << { r4 } { r4 } >> c'2.", "c1 | c1"), tmp_path)
    assert len(pausas(raiz)) == 1


@pytest.mark.lilypond
def test_pausa_escondida(tmp_path):
    raiz = xml_de(piano("r4 \\once \\omit Rest r4 c'2", "c1"), tmp_path)
    assert [p[2] for p in pausas(raiz)] == [None, "no"]


@pytest.mark.lilypond
def test_formula_escondida(tmp_path):
    raiz = xml_de(piano("\\time 3/4 c'2. | \\once \\omit Score.TimeSignature \\omit Staff.TimeSignature "
                        "\\time 4/4 c'1", "c2. | \\omit Staff.TimeSignature c1"), tmp_path)
    assert [t.get("print-object") for t in raiz.iter("time")] == [None, "no"]
```

## Armadilhas

- Não apague a pausa escondida nem a fórmula escondida: o tempo do compasso depende delas.
- `formulas` percorre compassos e `medidas` em paralelo (`zip`); as duas listas têm o mesmo tamanho e a mesma ordem.

## Critérios

| # | Comando (na raiz do projeto) | Resultado esperado | Hoje |
|---|---|---|---|
| 1 | `.venv/bin/python -m pytest -q testes/test_correcao_15.py` | `4 passed`, nenhum `failed` nem `skipped` | falha: o arquivo de teste ainda não existe; com ele e sem a correção, 4 falham |
| 2 | `.venv/bin/python -m pytest -q` | `132 passed`, nenhum `failed` nem `skipped` | passa, com 128 testes |
| 3 | `.venv/bin/python docs/planos/correcoes/regua/conferir_regua.py 15` | a última linha é `REGUA DO PASSO 15: OK` | falha: `pausas=42`, `formulas=3` |

O critério 3 converte as 50 peças e demora cerca de 2 minutos.

## Efeito na régua

| Campo | Antes deste passo | Depois |
|---|---|---|
| `pausas` | 42 | 0 |
| `formulas` | 3 | 0 |
| `avisos` | 4 | 2 |

- Não pode piorar: todos os outros campos ficam **iguais** aos do passo anterior. A medida é determinística;
  qualquer diferença é desvio.

<details><summary>Régua completa esperada depois deste passo</summary>

```
sem_saida=0
notas=1
valores=1
pausas=0
formulas=0
quialteras=0
acidentes=0
armaduras=0
claves=1
oitavas=0
hastes=1
tremolos=0
dinamicas=0
pedais=0
repeticoes=4
ligaduras=2
sinais=0
dedos=0
textos=0
avisos=2
feixes=279
```

</details>
