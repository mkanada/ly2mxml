# 01 - Converter os arquivos antigos que hoje falham

## Objetivo

Seis das 50 peças da régua não geram MusicXML nenhum. Depois deste passo todas geram. Sem isso, os outros defeitos delas nem aparecem na medida.

## Antes de começar

- Nenhum passo anterior. A árvore de trabalho está limpa: `git status --short` só mostra arquivos que o git
  já não acompanhava antes (configurações de ferramentas, na raiz).

## Arquivos

- `conversor/compat.py` (alterar)
- `conversor/lilypond.py` (alterar)
- `conversor/notacao.py` (alterar)
- `testes/conftest.py` (alterar)
- `testes/test_correcao_01.py` (criar)

## O que fazer

São três causas diferentes:

- **Arquivo incluído em sintaxe antiga.** A peça traz `\include "notas.ly"`. O `convert-ly` roda só no
  arquivo principal, e o LilyPond 2.26 lê o incluído ainda na sintaxe velha. A correção converte também
  os incluídos que estão na pasta da peça e os põe em `tmp/incluidos`, que entra no `-I` **antes** da
  pasta original.
- **`\unaCorda` derruba a montagem.** O nome no music21 é `PedalType.Soft`, e não `SoftPedal`.
- **Duas construções em Scheme que o `convert-ly` não troca.** São o `#(revert-auto-beam-setting ...)`
  e um `define` dentro de `if` no bloco `\paper`. Nenhuma das duas muda a música.

O `conftest.py` ganha três ajudantes (`xml_de`, `piano`, `partitura_de`) que os testes de todos os
passos seguintes usam.

O código exato está abaixo. Ele já foi testado nesta ordem, então não é preciso adaptar nada. Há um comando
que grava os arquivos novos e aplica os blocos `diff` deste documento:

```bash
.venv/bin/python docs/planos/correcoes/aplicar.py 1
```

Também pode ser feito à mão, com `Write` e `Edit`; o resultado tem de ser o mesmo. Depois leia o
`git diff` e confira que ele faz o que está descrito acima.

### `conversor/compat.py` (alterar)

```diff
diff --git a/conversor/compat.py b/conversor/compat.py
index 0adace2..c30cc9f 100644
--- a/conversor/compat.py
+++ b/conversor/compat.py
@@ -24,6 +24,15 @@ DEPOIS = [
     ("override-auto-beam-setting",
      re.compile(r"#\(override-auto-beam-setting[^\n]*\)"),
      lambda m: ""),
+    # `#(revert-auto-beam-setting ...)`: o par dele, também removido.
+    ("revert-auto-beam-setting",
+     re.compile(r"#\(revert-auto-beam-setting[^\n]*\)"),
+     lambda m: ""),
+    # `#(if (equal? paper-width ...) (define system-count 12))`: o Guile 3 não aceita `define`
+    # dentro de `if`; só mudava a paginação.
+    ("define dentro de if no papel",
+     re.compile(r"#\(if \(equal\? paper-width[^\n]*?\(define [^()\n]*\)\)"),
+     lambda m: ""),
     # `\applyMusic #unfold-repeats \x` (2.8) virou `\unfoldRepeats \x`.
     ("applyMusic unfold-repeats",
      re.compile(r"\\applyMusic\s+#unfold-repeats"),
```

### `conversor/lilypond.py` (alterar)

```diff
diff --git a/conversor/lilypond.py b/conversor/lilypond.py
index 0ec6275..024d82a 100644
--- a/conversor/lilypond.py
+++ b/conversor/lilypond.py
@@ -58,11 +58,8 @@ def linhas_de_erro(log: str) -> str:
     return "\n".join(erros) if erros else log.strip()[-2000:]
 
 
-def _atualizar(arq: Path, tmp: Path, base: str):
-    """Escreve em `tmp` a cópia de `arq` na sintaxe 2.26 (`convert-ly` e `compat`).
-
-    Devolve `(caminho da cópia, regras de compat aplicadas)`.
-    """
+def _texto_atualizado(arq: Path, tmp: Path, base: str):
+    """O texto de `arq` na sintaxe 2.26 (`convert-ly` e `compat`) e as regras aplicadas."""
     texto, antes = compat.antes_do_convert(arq.read_text(encoding="utf-8", errors="replace"))
     original = tmp / f"{base}-original.ly"
     original.write_text(texto, encoding="utf-8")
@@ -71,9 +68,46 @@ def _atualizar(arq: Path, tmp: Path, base: str):
     if r.returncode != 0:
         raise ErroConvertLy(f"convert-ly falhou para {arq.name}:\n{r.stderr.strip()}")
     texto, depois = compat.depois_do_convert(r.stdout)
+    return texto, antes + depois
+
+
+def _incluidos(arq: Path):
+    """Os arquivos que `arq` inclui (direta ou indiretamente) e que estão na pasta dele:
+    `{caminho relativo à pasta: arquivo}`. Os do próprio LilyPond ficam de fora."""
+    pasta = arq.parent.resolve()
+    achados, fila = {}, [arq]
+    while fila:
+        texto = fila.pop().read_text(encoding="utf-8", errors="replace")
+        for nome in re.findall(r'^[^%\n]*\\include\s*"([^"]+)"', texto, re.M):
+            alvo = (pasta / nome).resolve()
+            if nome not in achados and alvo.is_file() and alvo.is_relative_to(pasta) \
+                    and alvo != arq.resolve():
+                achados[nome] = alvo
+                fila.append(alvo)
+    return achados
+
+
+def _atualizar(arq: Path, tmp: Path, base: str):
+    """Escreve em `tmp` a cópia de `arq` na sintaxe 2.26, e em `tmp/incluidos` a dos arquivos que
+    ele inclui (chame o LilyPond com `-I tmp/incluidos` antes da pasta original).
+
+    Devolve `(caminho da cópia, regras de compat aplicadas)`.
+    """
+    texto, aplicadas = _texto_atualizado(arq, tmp, base)
     convertido = tmp / f"{base}-2.26.ly"
     convertido.write_text(texto, encoding="utf-8")
-    return convertido, antes + depois
+    incluidos = tmp / "incluidos"
+    incluidos.mkdir(exist_ok=True)
+    for k, (nome, alvo) in enumerate(_incluidos(arq).items()):
+        # Só os que têm `\\version`: sem ela o convert-ly não sabe de onde partir.
+        if versao_do_arquivo(alvo) is None:
+            continue
+        texto, regras = _texto_atualizado(alvo, tmp, f"{base}-incluido{k}")
+        copia = incluidos / nome
+        copia.parent.mkdir(parents=True, exist_ok=True)
+        copia.write_text(texto, encoding="utf-8")
+        aplicadas += [r for r in regras if r not in aplicadas]
+    return convertido, aplicadas
 
 
 def capturar(arq: Path, tmp: Path, sem_midi: bool = False, timeout: int | None = None,
@@ -103,7 +137,8 @@ def capturar(arq: Path, tmp: Path, sem_midi: bool = False, timeout: int | None =
     env = {**os.environ, "LY2MXML_EVENTOS": str(eventos),
            "LY2MXML_SEM_MIDI": "1" if sem_midi else ""}
     r = subprocess.run(
-        [str(lilypond), "-dno-print-pages", "-I", str(arq.parent), "-o", str(tmp / base),
+        [str(lilypond), "-dno-print-pages", "-I", str(tmp / "incluidos"),
+         "-I", str(arq.parent), "-o", str(tmp / base),
          str(envelope)],
         capture_output=True, text=True, errors="replace", env=env, timeout=timeout)
     captura = Captura(eventos, [tmp / n for n in midis_do_log(r.stderr)], r.stderr, versao,
@@ -136,7 +171,8 @@ def renderizar_svg(arq: Path, destino: Path, base: str | None = None) -> list[Pa
     with tempfile.TemporaryDirectory() as tmp:
         tmp = Path(tmp)
         convertido, _ = _atualizar(arq, tmp, base)
-        r = subprocess.run([str(BIN / "lilypond"), "-dbackend=svg", "-I", str(arq.parent),
+        r = subprocess.run([str(BIN / "lilypond"), "-dbackend=svg", "-I", str(tmp / "incluidos"),
+                            "-I", str(arq.parent),
                             "-o", str(tmp / "lily"), str(convertido)],
                            capture_output=True, text=True, errors="replace")
         numeradas = sorted((int(m.group(1)), p) for p in tmp.glob("lily-*.svg")
```

### `conversor/notacao.py` (alterar)

```diff
diff --git a/conversor/notacao.py b/conversor/notacao.py
index 460ca93..8462972 100644
--- a/conversor/notacao.py
+++ b/conversor/notacao.py
@@ -183,7 +183,7 @@ def _pedais(m, ps, parte, n_pauta, por_voz):
             marca = expressions.PedalMark(ini_elem, fim_elem)
             marca.pedalType = expressions.PedalType.Sustain if tipo == "sustain" else (
                 expressions.PedalType.Sostenuto if tipo == "sostenuto"
-                else expressions.PedalType.SoftPedal)
+                else expressions.PedalType.Soft)
             marca.pedalForm = expressions.PedalForm.Line
             parte.insert(0, marca)
 
```

### `testes/conftest.py` (alterar)

```diff
diff --git a/testes/conftest.py b/testes/conftest.py
index 660abd2..a870baf 100644
--- a/testes/conftest.py
+++ b/testes/conftest.py
@@ -1,5 +1,6 @@
 """Configuração comum dos testes: caminhos e o pulo dos testes que chamam o LilyPond."""
 import sys
+import xml.etree.ElementTree as ET
 from pathlib import Path
 
 import pytest
@@ -19,3 +20,26 @@ def pytest_collection_modifyitems(config, items):
     for item in items:
         if "lilypond" in item.keywords:
             item.add_marker(pular)
+
+
+def xml_de(texto, tmp):
+    """Converte o `.ly` dado em `texto` e devolve a raiz do MusicXML. `tmp`: a pasta do teste."""
+    from conversor import pipeline
+    ly = tmp / "x.ly"
+    ly.write_text('\\version "2.26.0"\n' + texto, encoding="utf-8")
+    r = pipeline.converter_peca(ly, tmp, tmp / "x.musicxml")
+    return ET.parse(r.gravadas[0].arquivo).getroot()
+
+
+def piano(cima, baixo, extra=""):
+    """Um `\\score` com duas pautas; `extra` entra entre elas (um contexto `Dynamics`, por exemplo)."""
+    return (f"\\score {{ \\new PianoStaff << \\new Staff {{ {cima} }} {extra} "
+            f"\\new Staff {{ \\clef bass {baixo} }} >> \\layout {{ }} }}\n")
+
+
+def partitura_de(texto, tmp):
+    """A partitura lida da captura, sem montar o MusicXML."""
+    from conversor import eventos, lilypond
+    ly = tmp / "x.ly"
+    ly.write_text('\\version "2.26.0"\n' + texto, encoding="utf-8")
+    return eventos.ler(lilypond.capturar(ly, tmp, sem_midi=True).eventos)[0]
```

### `testes/test_correcao_01.py` (criar)

```python
"""Correção 01: arquivos antigos que não convertiam."""
import xml.etree.ElementTree as ET

import pytest

from conftest import piano, xml_de
from conversor import compat


@pytest.mark.lilypond
def test_arquivo_incluido_em_sintaxe_antiga(tmp_path):
    from conversor import pipeline
    (tmp_path / "notas.ly").write_text(
        '\\version "2.10.3"\nmao = { #(set-octavation 1) c\'\'\'4 d\'\'\' #(set-octavation 0) e\'\'2 }\n',
        encoding="utf-8")
    ly = tmp_path / "peca.ly"
    ly.write_text('\\version "2.10.3"\n\\include "notas.ly"\n\\score { \\new Staff \\mao \\layout { } }\n',
                  encoding="utf-8")
    saida = tmp_path / "tmp"
    saida.mkdir()
    r = pipeline.converter_peca(ly, saida, saida / "x.musicxml")
    notas = list(ET.parse(r.gravadas[0].arquivo).getroot().iter("note"))
    assert [n.findtext("pitch/step") for n in notas] == ["C", "D", "E"]


@pytest.mark.lilypond
def test_una_corda_nao_derruba(tmp_path):
    raiz = xml_de(piano("c'2 d'", "c2\\unaCorda d\\treCorde"), tmp_path)
    assert len(list(raiz.iter("note"))) == 4


def test_revert_auto_beam_setting_sai():
    texto, regras = compat.depois_do_convert("#(revert-auto-beam-setting '(end * * * *) 3 8)\nc4")
    assert "revert-auto-beam" not in texto and "c4" in texto
    assert regras == ["revert-auto-beam-setting"]


def test_define_dentro_de_if_no_papel_sai():
    texto, regras = compat.depois_do_convert(
        "\\paper { #(if (equal? paper-width (* mm 210)) (define system-count 12)) }")
    assert "define" not in texto and texto.count("}") == 1
    assert regras == ["define dentro de if no papel"]
```

## Armadilhas

- Um incluído sem `\version` fica como está: sem a versão, o `convert-ly` não sabe de onde partir.
- Os arquivos do próprio LilyPond (`english.ly`, por exemplo) não estão na pasta da peça e não podem ser copiados. É o que o teste `alvo.is_file() and alvo.is_relative_to(pasta)` garante.
- O original em `dados/` nunca é alterado; tudo vai para `tmp`.

## Critérios

| # | Comando (na raiz do projeto) | Resultado esperado | Hoje |
|---|---|---|---|
| 1 | `.venv/bin/python -m pytest -q testes/test_correcao_01.py` | `4 passed`, nenhum `failed` nem `skipped` | falha: o arquivo de teste ainda não existe; com ele e sem a correção, 4 falham |
| 2 | `.venv/bin/python -m pytest -q` | `73 passed`, nenhum `failed` nem `skipped` | passa, com 69 testes |
| 3 | `.venv/bin/python docs/planos/correcoes/regua/conferir_regua.py 1` | a última linha é `REGUA DO PASSO 01: OK` | falha: `sem_saida=6` |

O critério 3 converte as 50 peças e demora cerca de 2 minutos.

## Efeito na régua

| Campo | Antes deste passo | Depois |
|---|---|---|
| `sem_saida` | 6 | 0 |
| `notas` | 8555 | 9219 |
| `valores` | 30 | 31 |
| `pausas` | 446 | 492 |
| `formulas` | 1 | 3 |
| `quialteras` | 1516 | 1816 |
| `acidentes` | 2120 | 2982 |
| `armaduras` | 8 | 13 |
| `claves` | 68 | 81 |
| `oitavas` | 136 | 148 |
| `hastes` | 41558 | 54996 |
| `dinamicas` | 614 | 800 |
| `pedais` | 324 | 1435 |
| `ligaduras` | 690 | 997 |
| `sinais` | 761 | 906 |
| `dedos` | 157 | 177 |
| `textos` | 388 | 622 |
| `avisos` | 4 | 10 |
| `feixes` | 5222 | 7095 |

- Sobe, e é o esperado: `notas`, `valores`, `pausas`, `formulas`, `quialteras`, `acidentes`, `armaduras`, `claves`, `oitavas`, `hastes`, `dinamicas`, `pedais`, `ligaduras`, `sinais`, `dedos`, `textos`, `avisos`, `feixes`. As seis peças que não convertiam passam a ser medidas, com os defeitos que os próximos passos corrigem.
- Não pode piorar: todos os outros campos ficam **iguais** aos do passo anterior. A medida é determinística;
  qualquer diferença é desvio.

<details><summary>Régua completa esperada depois deste passo</summary>

```
sem_saida=0
notas=9219
valores=31
pausas=492
formulas=3
quialteras=1816
acidentes=2982
armaduras=13
claves=81
oitavas=148
hastes=54996
tremolos=162
dinamicas=800
pedais=1435
repeticoes=4
ligaduras=997
sinais=906
dedos=177
textos=622
avisos=10
feixes=7095
```

</details>
