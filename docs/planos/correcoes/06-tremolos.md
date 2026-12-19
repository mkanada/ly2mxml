# 06 - Trêmulos

## Objetivo

`c4:16` ganha os traços na haste, e `\repeat tremolo` vira o trêmulo entre duas notas, com o valor certo.

## Antes de começar

- O passo 05 está pronto: `.venv/bin/python -m pytest -q testes/test_correcao_05.py` passa.
- `git diff --stat` não mostra nada: o passo anterior já teve o seu commit.

## Arquivos

- `conversor/impressao.py` (alterar)
- `conversor/montagem.py` (alterar)
- `testes/test_correcao_06.py` (criar)

## O que fazer

Hoje o trêmulo entre duas notas sai como duas notas comuns, com metade da duração, e a captura só avisa.
No MusicXML, cada uma das duas é escrita com o valor do trêmulo inteiro (`<type>`), dura a metade
(`<time-modification>` 2 para 1) e traz `<tremolo type="start">` ou `"stop"`.

O código exato está abaixo. Ele já foi testado nesta ordem, então não é preciso adaptar nada. Há um comando
que grava os arquivos novos e aplica os blocos `diff` deste documento:

```bash
.venv/bin/python docs/planos/correcoes/aplicar.py 6
```

Também pode ser feito à mão, com `Write` e `Edit`; o resultado tem de ser o mesmo. Depois leia o
`git diff` e confira que ele faz o que está descrito acima.

### `conversor/impressao.py` (alterar)

```diff
diff --git a/conversor/impressao.py b/conversor/impressao.py
index e175a77..90e963f 100644
--- a/conversor/impressao.py
+++ b/conversor/impressao.py
@@ -33,6 +33,20 @@ def _tirar(pai, tag):
         pai.remove(el)
 
 
+def _notacoes(nota, grupo=None):
+    """O `<notations>` da nota (e, dentro dele, o `<grupo>`), criados se preciso."""
+    el = nota.find("notations")
+    if el is None:
+        el = _novo(nota, "notations")
+    if grupo is None:
+        return el
+    dentro = el.find(grupo)
+    if dentro is None:
+        dentro = el.makeelement(grupo, {})
+        el.append(dentro)
+    return dentro
+
+
 def _cabeca_de(nota, ps):
     """`(cabeça impressa, é a primeira parte da nota)`; `(None, False)` para pausa."""
     m = re.fullmatch(r"n(\d+)(\.\d+)?", nota.get("id") or "")
@@ -93,6 +107,41 @@ def feixes(raiz, ps):
                 _novo(nota, "beam", valor, number=str(nivel))
 
 
+def tremolos(raiz, ps):
+    """Traços na haste (`c4:16`) e trêmulo entre duas notas (`\\repeat tremolo`)."""
+    from .montagem import TIPOS
+    abertos = {}
+    for nota in raiz.iter("note"):
+        cabeca, primeira = _cabeca_de(nota, ps)
+        if cabeca is None or not primeira:
+            continue
+        acorde = nota.find("chord") is not None
+        if cabeca.tremolo and not acorde:
+            el = _notacoes(nota, "ornaments")
+            t = el.makeelement("tremolo", {"type": "single"})
+            t.text = str(cabeca.tremolo)
+            el.append(t)
+        if cabeca.vao:
+            # Cada nota é escrita com o valor do trêmulo inteiro e dura a metade.
+            nota.find("type").text = TIPOS[cabeca.fig]
+            _tirar(nota, "time-modification")
+            tm = _novo(nota, "time-modification")
+            for tag, texto in (("actual-notes", "2"), ("normal-notes", "1")):
+                el = tm.makeelement(tag, {})
+                el.text = texto
+                tm.append(el)
+            notacoes = nota.find("notations")
+            if notacoes is not None:
+                _tirar(notacoes, "tuplet")
+            if not acorde:
+                tipo = "stop" if cabeca.feixe in abertos else "start"
+                abertos[cabeca.feixe] = True
+                el = _notacoes(nota, "ornaments")
+                t = el.makeelement("tremolo", {"type": tipo})
+                t.text = str(max(cabeca.barras))
+                el.append(t)
+
+
 def armaduras(raiz, ps, pautas, quintas):
     """Armadura de cada pauta em todo compasso em que ela muda.
 
```

### `conversor/montagem.py` (alterar)

```diff
diff --git a/conversor/montagem.py b/conversor/montagem.py
index cc48adb..06cd611 100644
--- a/conversor/montagem.py
+++ b/conversor/montagem.py
@@ -856,6 +856,7 @@ def _pos_processar(m, saida: Path):
     impressao.acidentes(raiz, m.ps)
     impressao.hastes(raiz, m.ps)
     impressao.feixes(raiz, m.ps)
+    impressao.tremolos(raiz, m.ps)
     impressao.armaduras(raiz, m.ps, m.n_pautas, m.quintas)
     ET.indent(raiz, space="  ")
     saida.write_text(CABECALHO_XML + ET.tostring(raiz, encoding="unicode") + "\n",
```

### `testes/test_correcao_06.py` (criar)

```python
"""Correção 06: trêmulos."""
import pytest

from conftest import xml_de


def tremolos(musica, tmp):
    raiz = xml_de("\\score { \\new Staff { " + musica + " } \\layout { } }\n", tmp)
    return raiz, [(t.get("type"), t.text) for t in raiz.iter("tremolo")]


@pytest.mark.lilypond
def test_tracos_na_haste(tmp_path):
    _, achados = tremolos("c'2:16 <c' e'>4:8 c'4", tmp_path)
    assert achados == [("single", "2"), ("single", "1")]


@pytest.mark.lilypond
def test_tremolo_entre_duas_notas(tmp_path):
    raiz, achados = tremolos("\\repeat tremolo 8 { c'32 e' } c'2", tmp_path)
    assert achados == [("start", "3"), ("stop", "3")]
    notas = list(raiz.iter("note"))[:2]
    assert [n.findtext("type") for n in notas] == ["half", "half"]
    assert [n.findtext("time-modification/actual-notes") for n in notas] == ["2", "2"]
    assert notas[0].findtext("duration") == str(int(raiz.findtext(".//divisions")))


@pytest.mark.lilypond
def test_tremolo_entre_acordes(tmp_path):
    _, achados = tremolos("\\repeat tremolo 8 { <c' g'>16 <e' c''> }", tmp_path)
    assert achados == [("start", "2"), ("stop", "2")]
```

## Armadilhas

- O `<tuplet>` que o music21 põe por causa da duração pela metade tem de sair: não é quiáltera.
- Num acorde, os `<tremolo>` vão só na primeira nota; o `<type>` e a `<time-modification>` vão em todas.

## Critérios

| # | Comando (na raiz do projeto) | Resultado esperado | Hoje |
|---|---|---|---|
| 1 | `.venv/bin/python -m pytest -q testes/test_correcao_06.py` | `3 passed`, nenhum `failed` nem `skipped` | falha: o arquivo de teste ainda não existe; com ele e sem a correção, 3 falham |
| 2 | `.venv/bin/python -m pytest -q` | `90 passed`, nenhum `failed` nem `skipped` | passa, com 87 testes |
| 3 | `.venv/bin/python docs/planos/correcoes/regua/conferir_regua.py 6` | a última linha é `REGUA DO PASSO 06: OK` | falha: `tremolos=162` |

O critério 3 converte as 50 peças e demora cerca de 2 minutos.

## Efeito na régua

| Campo | Antes deste passo | Depois |
|---|---|---|
| `valores` | 50 | 18 |
| `tremolos` | 162 | 0 |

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
