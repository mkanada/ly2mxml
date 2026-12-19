# 04 - Hastes e barras de colcheia

## Objetivo

A direção das hastes e os grupos de barras de colcheia passam a ser os da partitura.

## Antes de começar

- O passo 03 está pronto: `.venv/bin/python -m pytest -q testes/test_correcao_03.py` passa.
- `git diff --stat` não mostra nada: o passo anterior já teve o seu commit.

## Arquivos

- `conversor/impressao.py` (alterar)
- `conversor/montagem.py` (alterar)
- `testes/test_correcao_04.py` (criar)

## O que fazer

Sem a direção da haste, o leitor junta as vozes de um jeito que confunde: duas vozes na mesma pauta ficam
com as hastes para o mesmo lado. Nos grupos de colcheias, o `makeBeams` do music21 ignora o que o
compositor escreveu. As duas informações já estão na linha `cabeca` desde o passo 02; aqui só entram no
XML.

O campo `feixes` da régua não chega a zero. O que sobra são barras que ligam notas das duas pautas, que o
leitor do app não desenha. Isso só muda a aparência e está aceito no objetivo.

O código exato está abaixo. Ele já foi testado nesta ordem, então não é preciso adaptar nada. Há um comando
que grava os arquivos novos e aplica os blocos `diff` deste documento:

```bash
.venv/bin/python docs/planos/correcoes/aplicar.py 4
```

Também pode ser feito à mão, com `Write` e `Edit`; o resultado tem de ser o mesmo. Depois leia o
`git diff` e confira que ele faz o que está descrito acima.

### `conversor/impressao.py` (alterar)

```diff
diff --git a/conversor/impressao.py b/conversor/impressao.py
index 1ed992b..cb38b84 100644
--- a/conversor/impressao.py
+++ b/conversor/impressao.py
@@ -52,3 +52,42 @@ def acidentes(raiz, ps):
         el = _novo(nota, "accidental", ACIDENTES[quartos])
         if cabeca.cautela:
             el.set("parentheses", "yes")
+
+
+def hastes(raiz, ps):
+    for nota in raiz.iter("note"):
+        _tirar(nota, "stem")
+        cabeca, _ = _cabeca_de(nota, ps)
+        if cabeca is not None and cabeca.haste:
+            _novo(nota, "stem", "up" if cabeca.haste > 0 else "down")
+
+
+def feixes(raiz, ps):
+    """Barras de colcheia como o LilyPond as agrupou, dentro de cada voz do MusicXML."""
+    grupos = {}
+    for parte in raiz.iter("part"):
+        for nota in parte.iter("note"):
+            _tirar(nota, "beam")
+            cabeca, primeira = _cabeca_de(nota, ps)
+            if cabeca is None or not primeira or not cabeca.feixe or cabeca.vao \
+                    or nota.find("chord") is not None:
+                continue
+            grupos.setdefault((cabeca.feixe, nota.findtext("voice")), []).append((nota, cabeca.barras))
+    for grupo in grupos.values():
+        if len(grupo) < 2:
+            continue
+        for i, (nota, (esq, dir_)) in enumerate(grupo):
+            antes = grupo[i - 1][1][1] if i > 0 else 0
+            depois = grupo[i + 1][1][0] if i + 1 < len(grupo) else 0
+            for nivel in range(1, max(esq, dir_) + 1):
+                liga_antes = i > 0 and nivel <= min(max(esq, 1), max(antes, 1))
+                liga_depois = i + 1 < len(grupo) and nivel <= min(max(dir_, 1), max(depois, 1))
+                if liga_antes and liga_depois:
+                    valor = "continue"
+                elif liga_depois:
+                    valor = "begin"
+                elif liga_antes:
+                    valor = "end"
+                else:
+                    valor = "forward hook" if nivel <= dir_ else "backward hook"
+                _novo(nota, "beam", valor, number=str(nivel))
```

### `conversor/montagem.py` (alterar)

```diff
diff --git a/conversor/montagem.py b/conversor/montagem.py
index 0e45c0f..6e556d3 100644
--- a/conversor/montagem.py
+++ b/conversor/montagem.py
@@ -799,11 +799,6 @@ def _gravar(m, sc, saida: Path):
         for md in parte.getElementsByClass(stream.Measure):
             for v in md.voices:
                 stream.makeNotation.makeTupletBrackets(v, inPlace=True)
-            try:
-                md.makeBeams(inPlace=True, setStemDirections=False)
-            except Exception as erro:       # compasso estourado ou fórmula ausente
-                m.avisar(f"feixes não calculados no compasso {md.number}: "
-                         f"{type(erro).__name__}: {erro}")
     antes = defaults.divisionsPerQuarter
     defaults.divisionsPerQuarter = _divisoes(m, antes)
     try:
@@ -855,6 +850,8 @@ def _pos_processar(m, saida: Path):
                 compasso.set("implicit", "yes")
             _numerar_armaduras(compasso)
     impressao.acidentes(raiz, m.ps)
+    impressao.hastes(raiz, m.ps)
+    impressao.feixes(raiz, m.ps)
     ET.indent(raiz, space="  ")
     saida.write_text(CABECALHO_XML + ET.tostring(raiz, encoding="unicode") + "\n",
                      encoding="utf-8")
```

### `testes/test_correcao_04.py` (criar)

```python
"""Correção 04: hastes e barras de colcheia como impressas."""
import pytest

from conftest import xml_de


def converter(musica, tmp):
    return list(xml_de("\\score { \\new Staff { " + musica + " } \\layout { } }\n", tmp).iter("note"))


@pytest.mark.lilypond
def test_hastes(tmp_path):
    notas = converter("c'4 c''' \\stemUp c''' \\stemNeutral c' | c'1", tmp_path)
    assert [n.findtext("stem") for n in notas] == ["up", "down", "up", "up", None]


@pytest.mark.lilypond
def test_barras_escritas_a_mao(tmp_path):
    notas = converter("c'8[ d' e'] f' c'8 d' \\autoBeamOff e' f'", tmp_path)
    assert [n.findtext("beam") for n in notas] == ["begin", "continue", "end", None,
                                                   "begin", "end", None, None]


@pytest.mark.lilypond
def test_gancho_da_semicolcheia(tmp_path):
    notas = converter("c'8.[ d'16] e'4 r2", tmp_path)
    assert [[(b.get("number"), b.text) for b in n.findall("beam")] for n in notas[:2]] == [
        [("1", "begin")], [("1", "end"), ("2", "backward hook")]]
```

## Armadilhas

- O grupo é separado por `(feixe, voz)`: uma barra entre as pautas tem notas de vozes diferentes do MusicXML, e um grupo misturado gera `begin` sem `end`.
- A nota com `vao > 0` é de trêmulo e fica fora daqui (passo 06).
- Num acorde, só a primeira `<note>` leva `<beam>`; a haste vai em todas.

## Critérios

| # | Comando (na raiz do projeto) | Resultado esperado | Hoje |
|---|---|---|---|
| 1 | `.venv/bin/python -m pytest -q testes/test_correcao_04.py` | `3 passed`, nenhum `failed` nem `skipped` | falha: o arquivo de teste ainda não existe; com ele e sem a correção, 2 falham, 1 passa |
| 2 | `.venv/bin/python -m pytest -q` | `84 passed`, nenhum `failed` nem `skipped` | passa, com 81 testes |
| 3 | `.venv/bin/python docs/planos/correcoes/regua/conferir_regua.py 4` | a última linha é `REGUA DO PASSO 04: OK` | falha: `hastes=58850`, `feixes=6761` |

O critério 3 converte as 50 peças e demora cerca de 2 minutos.

## Efeito na régua

| Campo | Antes deste passo | Depois |
|---|---|---|
| `hastes` | 58850 | 1 |
| `feixes` | 6761 | 279 |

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
