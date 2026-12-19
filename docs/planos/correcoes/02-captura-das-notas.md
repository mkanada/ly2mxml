# 02 - A captura diz como cada nota foi impressa

## Objetivo

O conversor passa a saber, para cada nota, se ela saiu com acidente, para que lado vai a haste e com quais notas divide a barra de colcheia. É a base dos passos 03, 04 e 06; sozinho, este passo não muda o MusicXML.

## Antes de começar

- O passo 01 está pronto: `.venv/bin/python -m pytest -q testes/test_correcao_01.py` passa.
- `git diff --stat` não mostra nada: o passo anterior já teve o seu commit.

## Arquivos

- `conversor/eventos.py` (alterar)
- `ly/captura.ly` (alterar)
- `testes/test_captura.py` (alterar)
- `testes/test_correcao_02.py` (criar)
- `testes/test_eventos.py` (alterar)
- `docs/passos/01-formato-eventos.md` (alterar)
- `testes/ly/01-contrato.eventos.jsonl` (alterar): gerado de novo por comando

## O que fazer

Hoje o conversor recebe as notas e **adivinha** o desenho com as regras do music21, que não são as do
LilyPond. A correção é perguntar ao LilyPond. Ele cria um objeto gráfico (*grob*) para cada símbolo, e
esse objeto só está completo no fim da partitura. Por isso o engraver de `Score` guarda as cabeças de
nota em `acknowledgers` e as descreve no `finalize`.

Cada nota recebe um número (`n`), que sai na linha `nota` e na linha nova `cabeca`. É por ele que o Python
junta as duas. O contrato dos eventos sobe para o formato 3.

O arquivo `testes/ly/01-contrato.eventos.jsonl` é a saída esperada da captura para o exemplo do contrato.
Como o formato mudou, ele **tem de** ser gerado de novo. Isso não afrouxa o teste: o conteúdo novo é o
das linhas descritas no documento 01.

O código exato está abaixo. Ele já foi testado nesta ordem, então não é preciso adaptar nada. Há um comando
que grava os arquivos novos e aplica os blocos `diff` deste documento:

```bash
.venv/bin/python docs/planos/correcoes/aplicar.py 2
```

Também pode ser feito à mão, com `Write` e `Edit`; o resultado tem de ser o mesmo. Depois leia o
`git diff` e confira que ele faz o que está descrito acima.

Em seguida, gere de novo a saída esperada do exemplo do contrato:

```bash
scripts/ly2json.sh testes/ly/01-contrato.ly saida/contrato
cp saida/contrato/01-contrato.eventos.jsonl testes/ly/01-contrato.eventos.jsonl
```

### `conversor/eventos.py` (alterar)

```diff
diff --git a/conversor/eventos.py b/conversor/eventos.py
index b6294e6..f0b29e9 100644
--- a/conversor/eventos.py
+++ b/conversor/eventos.py
@@ -10,7 +10,7 @@ from dataclasses import dataclass, field
 from fractions import Fraction
 from pathlib import Path
 
-FORMATOS = (1, 2)       # o 2 acrescenta as linhas de notação (passo 18); o leitor aceita os dois
+FORMATOS = (1, 2, 3)    # 2: linhas de notação (passo 18); 3: linhas `cabeca`
 
 ZERO = Fraction(0)
 # Maior distância entre o fim de uma nota ligada e o acorde de destino na mesma voz (um arpejo
@@ -28,6 +28,20 @@ class Altura:
     nota: int            # 0 = dó ... 6 = si
     alt: Fraction        # em tons: 1/2 = sustenido
     midi: int
+    n: int = 0           # número da nota na captura (0: formato antigo)
+
+
+@dataclass(slots=True)
+class Cabeca:
+    """Como o LilyPond imprimiu uma nota."""
+    acidente: bool
+    cautela: bool        # acidente entre parênteses
+    haste: int           # 1 para cima, -1 para baixo, 0 sem haste ou não se sabe
+    feixe: int           # número da barra de colcheia (0: nenhuma)
+    barras: tuple        # barras à esquerda e à direita da haste
+    vao: int             # > 0: trêmulo entre duas notas
+    tremolo: int         # traços na haste
+    fig: int = 2
 
 
 @dataclass(slots=True)
@@ -176,17 +190,18 @@ class Partitura:
     ottavas: dict[int, list[tuple]] = field(default_factory=dict)  # pauta -> [(t, n)]
     estilos_formula: dict[int, list[tuple]] = field(default_factory=dict)  # pauta -> [(t, estilo)]
     metadados: dict = field(default_factory=dict)
+    cabecas: dict[int, Cabeca] = field(default_factory=dict)   # número da nota -> impressão
 
 
 def _fr(x):
     return Fraction(x)
 
 
-def _altura(d, midi=None):
+def _altura(d, midi=None, n=0):
     nota, oitava, alt = d["nota"], d["oitava"], _fr(d["alt"])
     if midi is None:
         midi = 60 + 12 * oitava + (0, 2, 4, 5, 7, 9, 11)[nota] + int(alt * 2)
-    return Altura(oitava, nota, alt, midi)
+    return Altura(oitava, nota, alt, midi, n)
 
 
 def _figura(e):
@@ -281,6 +296,9 @@ def ler_linhas(linhas) -> list[Partitura]:
             da(p).estilos_formula.setdefault(e["pauta"], []).append((_fr(e["t"]), e["estilo"]))
         elif tipo == "metadados":
             da(p).metadados = dict(e["campos"])
+        elif tipo == "cabeca":
+            da(p).cabecas[e["n"]] = Cabeca(e["acidente"], e["cautela"], e["haste"], e["feixe"],
+                                           tuple(e["barras"]), e["vao"], e["tremolo"])
         elif tipo == "fim":
             da(p).fim = _fr(e["t"])
         elif tipo == "aviso":
@@ -295,6 +313,9 @@ def ler_linhas(linhas) -> list[Partitura]:
                     alvo.avisos.append(f"linha de tipo desconhecido ignorada: {tipo}")
 
     for p, ps in partituras.items():
+        for e in notas.get(p, []):
+            if e.get("n") in ps.cabecas:
+                ps.cabecas[e["n"]].fig = e["fig"]
         _montar_acordes(ps, notas.get(p, []))
         _ligaduras(ps)
         _decorar(ps, decoracoes.get(p, []))
@@ -344,7 +365,7 @@ def _montar_acordes(ps, linhas):
                     ps.avisos.append(f"altura repetida no acorde removida (c={e['c']}, t={t})")
                     continue
                 vistos.add(e["midi"])
-                alturas.append(_altura(e["altura"], e["midi"]))
+                alturas.append(_altura(e["altura"], e["midi"], e.get("n", 0)))
                 ligs.append(bool(e["lig"]))
             primeiro = grupo[0]
             if voz not in ps.vozes:
```

### `ly/captura.ly` (alterar)

```diff
diff --git a/ly/captura.ly b/ly/captura.ly
index 5bdc2a3..b77f8ed 100644
--- a/ly/captura.ly
+++ b/ly/captura.ly
@@ -93,7 +93,7 @@
 
 % Primeira linha do arquivo, uma vez só, quando este arquivo é carregado
 % (antes do .ly do usuário, que vem depois no envelope).
-#(emitir `((tipo . "cabecalho") (formato . 2) (lilypond . ,(lilypond-version))))
+#(emitir `((tipo . "cabecalho") (formato . 3) (lilypond . ,(lilypond-version))))
 
 % Contadores por partitura (passo 03): voz e pauta recomeçam a cada `\score`.
 % São zerados no `initialize` do engraver de `Score`, criado antes das pautas
@@ -101,6 +101,10 @@
 #(define captura-n-partitura 0)
 #(define captura-n-voz 0)
 #(define captura-n-pauta 0)
+% Correção 02: número de cada nota da partitura, e de evento `note-event` para esse número. A linha
+% `cabeca`, emitida no fim, usa o mesmo número para dizer como a nota foi impressa.
+#(define captura-n-nota 0)
+#(define captura-notas (make-hash-table))
 % De contexto `Staff` para número da pauta. O engraver de pauta (passo 04)
 % registra aqui; a voz consulta na hora do evento (segue o `\change Staff`).
 % Pautas que não são `Staff` (RhythmicStaff, TabStaff...) não entram: a voz
@@ -137,6 +141,11 @@
          #t
          #f)))
 
+#(define (captura-numerar-nota ev)
+   (set! captura-n-nota (1+ captura-n-nota))
+   (hashq-set! captura-notas ev captura-n-nota)
+   captura-n-nota)
+
 #(define (emitir-nota ctx voz ev lig-acorde)
    (let ((pitch (ly:event-property ev 'pitch)))
 
@@ -151,7 +160,7 @@
                 (def-flag (ly:context-grob-definition ctx 'Flag))
                 (cortada (equal? "grace"
                                  (assoc-get 'stroke-style (if (pair? def-flag) def-flag '()) #f)))
-                (base (append `((tipo . "nota"))
+                (base (append `((tipo . "nota") (n . ,(captura-numerar-nota ev)))
                               (campos-voz ctx voz)
                               `((altura . ,(objeto `((oitava . ,(ly:pitch-octave pitch))
                                                     (nota . ,(ly:pitch-notename pitch))
@@ -404,6 +413,56 @@
                cmd))
          (else (list (format #f "~a" cmd)))))
 
+% Correção 02: como cada nota foi impressa. Os símbolos (grobs) só estão completos no fim da
+% partitura; por isso o engraver de `Score` guarda as cabeças de nota e as descreve no `finalize`.
+#(define (captura-vivo? g) (and (ly:grob? g) (pair? (ly:grob-basic-properties g))))
+
+% Barra de colcheia entre duas pautas: a direção das hastes só existe depois do espaçamento, e
+% perguntar antes derruba o LilyPond.
+#(define (captura-entre-pautas? feixe)
+   (let* ((arr (ly:grob-object feixe 'stems #f))
+          (pautas (if arr
+                      (map (lambda (h) (ly:grob-object h 'staff-symbol #f)) (ly:grob-array->list arr))
+                      '())))
+     (and (pair? pautas) (any (lambda (s) (not (eq? s (car pautas)))) (cdr pautas)))))
+
+#(define (emitir-cabeca p grob feixes)
+   (let* ((ev (event-cause grob))
+          (n (and ev (hashq-ref captura-notas ev #f)))
+          (acid (ly:grob-object grob 'accidental-grob #f))
+          (haste (ly:grob-object grob 'stem #f))
+          (haste (and (captura-vivo? haste) haste))
+          (feixe (and haste (ly:grob-object haste 'beam #f)))
+          (feixe (and (captura-vivo? feixe) feixe))
+          (trem (and haste (ly:grob-object haste 'tremolo-flag #f)))
+          ;; O acidente da nota que chega ligada só sai se a ligadura quebrar a linha.
+          (impresso (and (captura-vivo? acid)
+                         (or (not (ly:grob-object acid 'tie #f))
+                             (eq? #t (ly:grob-property acid 'forced #f)))))
+          ;; Barra numa figura que não tem colchete (semínima, mínima, semibreve) é de trêmulo.
+          (sem-colchete (and feixe (<= (ly:grob-property haste 'duration-log 2) 2)))
+          (visivel (and haste (>= (ly:grob-property grob 'duration-log 0) 1)
+                        (ly:grob-property-data haste 'stencil)
+                        (not (and feixe (captura-entre-pautas? feixe)))))
+          (beaming (if feixe (ly:grob-property haste 'beaming '()) '()))
+          (quantos (lambda (x) (if (list? x) (length x) 0))))
+     (if n
+         (emitir `((tipo . "cabeca") (p . ,p) (n . ,n)
+                   (acidente . ,(and impresso #t))
+                   (cautela . ,(and impresso
+                                    (eq? #t (ly:grob-property acid 'parenthesized #f))))
+                   (haste . ,(if visivel (ly:grob-property haste 'direction 0) 0))
+                   (feixe . ,(if feixe
+                                 (or (hashq-ref feixes feixe #f)
+                                     (let ((k (1+ (hash-count (const #t) feixes))))
+                                       (hashq-set! feixes feixe k) k))
+                                 0))
+                   (barras . ,(if (pair? beaming)
+                                  (list (quantos (car beaming)) (quantos (cdr beaming)))
+                                  '(0 0)))
+                   (vao . ,(if feixe (max (ly:grob-property feixe 'gap-count 0) (if sem-colchete 1 0)) 0))
+                   (tremolo . ,(if (captura-vivo? trem) (ly:grob-property trem 'flag-count 0) 0)))))))
+
 % Engraver de Score: partitura/fim (passo 02), zeramento dos contadores
 % (passo 03) e a parte de tempo (passo 04): `compasso`, `formula`, `barra`,
 % `repeticao` e os ouvintes de `volta`, `rep-inicio` e `rep-fim`.
@@ -414,13 +473,18 @@
          (compasso-ant #f)
          (pos-ant #f)
          (formula-ant #f)
-         (metadados-emitidos #f))
+         (metadados-emitidos #f)
+         (cabecas '()))
      (make-engraver
+      (acknowledgers
+       ((note-head-interface eng grob fonte) (set! cabecas (cons grob cabecas))))
       ((initialize eng)
        (set! captura-n-voz 0)
        (set! captura-n-pauta 0)
        (set! captura-pautas (make-hash-table))
        (set! captura-vistos (make-hash-table))
+       (set! captura-n-nota 0)
+       (set! captura-notas (make-hash-table))
        (emitir `((tipo . "partitura") (p . ,p)
                  (so_midi . ,(eq? #t (ly:context-property ctx 'capturaSoMidi #f))))))
       (listeners
@@ -490,6 +554,8 @@
                              (campos-tempo ctx)
                              `((cmds . ,(map captura-comando-repeticao cmds))))))))
       ((finalize eng)
+       (let ((feixes (make-hash-table)))
+         (for-each (lambda (g) (if (captura-vivo? g) (emitir-cabeca p g feixes))) (reverse cabecas)))
        (emitir `((tipo . "fim") (p . ,p)
                  (t . ,(fracao (ly:moment-main (ly:context-current-moment ctx))))))))))
 
```

### `testes/test_captura.py` (alterar)

```diff
diff --git a/testes/test_captura.py b/testes/test_captura.py
index 84a81ed..9cf65c7 100644
--- a/testes/test_captura.py
+++ b/testes/test_captura.py
@@ -26,4 +26,4 @@ def test_cada_linha_e_um_json_valido_nas_tres_primeiras_pecas_de_teste(tmp_path)
                             str(tmp_path)], capture_output=True, text=True)
         assert r.returncode == 0, r.stderr
         linhas = [json.loads(l) for l in open(tmp_path / f"{nome}.eventos.jsonl")]
-        assert linhas[0] == {"tipo": "cabecalho", "formato": 2, "lilypond": "2.26.0"}
+        assert linhas[0] == {"tipo": "cabecalho", "formato": 3, "lilypond": "2.26.0"}
```

### `testes/test_correcao_02.py` (criar)

```python
"""Correção 02: a captura diz como cada nota foi impressa."""
import pytest

from conftest import partitura_de


def cabecas(texto, tmp):
    ps = partitura_de("\\score { \\new Staff { " + texto + " } \\layout { } }\n", tmp)
    return [ps.cabecas[a.alturas[0].n] for v in ps.vozes.values() for a in v.acordes if a.alturas]


@pytest.mark.lilypond
def test_acidente_e_cautela(tmp_path):
    c = cabecas("cis'4 cis' c' c'?", tmp_path)
    assert [x.acidente for x in c] == [True, False, True, True]
    assert [x.cautela for x in c] == [False, False, False, True]


@pytest.mark.lilypond
def test_haste_e_feixe(tmp_path):
    c = cabecas("c'8.[ d'16] c'''4 c'1*1/2", tmp_path)
    assert [x.haste for x in c] == [1, 1, -1, 0]
    assert c[0].feixe == c[1].feixe > 0 and c[2].feixe == 0
    assert [x.barras for x in c] == [(0, 1), (2, 0), (0, 0), (0, 0)]


@pytest.mark.lilypond
def test_tremolo(tmp_path):
    c = cabecas("c'2:16 \\repeat tremolo 8 { c'32 e' }", tmp_path)
    assert [x.tremolo for x in c] == [2, 0, 0] and [x.vao > 0 for x in c] == [False, True, True]
    assert c[1].fig == 1


@pytest.mark.lilypond
def test_cada_nota_tem_o_seu_numero(tmp_path):
    ps = partitura_de("\\score { \\new Staff { <c' e' g'>4 c' } \\layout { } }\n", tmp_path)
    numeros = [h.n for v in ps.vozes.values() for a in v.acordes for h in a.alturas]
    assert sorted(numeros) == [1, 2, 3, 4] and set(ps.cabecas) == {1, 2, 3, 4}
```

### `testes/test_eventos.py` (alterar)

```diff
diff --git a/testes/test_eventos.py b/testes/test_eventos.py
index 6c212b6..9dba2ed 100644
--- a/testes/test_eventos.py
+++ b/testes/test_eventos.py
@@ -119,8 +119,8 @@ def test_acorde_com_duracoes_diferentes_separa_e_avisa(tmp_path):
 
 
 def test_formato_diferente(tmp_path):
-    c = jsonl(tmp_path, {"tipo": "cabecalho", "formato": 3, "lilypond": "x"})
-    with pytest.raises(eventos.ErroFormato, match="formato 3"):
+    c = jsonl(tmp_path, {"tipo": "cabecalho", "formato": 4, "lilypond": "x"})
+    with pytest.raises(eventos.ErroFormato, match="formato 4"):
         eventos.ler(c)
 
 
```

### `docs/passos/01-formato-eventos.md` (alterar)

```diff
diff --git a/docs/passos/01-formato-eventos.md b/docs/passos/01-formato-eventos.md
index 6497943..faefbd3 100644
--- a/docs/passos/01-formato-eventos.md
+++ b/docs/passos/01-formato-eventos.md
@@ -206,6 +206,26 @@ e `pos`; o leitor pendura as de **acorde** no acorde da mesma voz em `(t, g)` ou
   valores em texto. A captura reconstrói o `\score` para entregá-los ao engraver de `Score`
   pela propriedade `capturaMetadados`.
 
+### Impressão das notas (formato 3, correção 02)
+
+O formato 3 só **acrescenta**; o leitor aceita o 1, o 2 e o 3. Os exemplos acima são do formato 2; o
+exemplo vigente é o arquivo `testes/ly/01-contrato.eventos.jsonl`.
+
+Toda linha `nota` ganha `n`: o número da nota na partitura, a partir de 1. Antes do `fim` sai uma
+linha `cabeca` por nota, com o mesmo `n`, dizendo como o LilyPond a imprimiu:
+
+```json
+{"tipo":"cabeca","p":1,"n":7,"acidente":true,"cautela":false,"haste":1,"feixe":2,"barras":[1,2],"vao":0,"tremolo":0}
+```
+
+- `acidente`: a nota saiu com acidente. `cautela`: entre parênteses (`cis'?`).
+- `haste`: `1` para cima, `-1` para baixo, `0` sem haste ou sem como saber (barra de colcheia entre as
+  duas pautas).
+- `feixe`: número da barra de colcheia que une a nota às outras; `0` sem barra. `barras`: quantas
+  barras à esquerda e à direita da haste.
+- `vao`: maior que `0` quando a barra é de trêmulo entre duas notas (`\repeat tremolo`).
+- `tremolo`: quantos traços a haste tem (`c4:16` tem 2).
+
 ### Avisos
 
 ```json
```

## Armadilhas

- Nunca pergunte a direção da haste (`'direction`) quando a barra de colcheia liga as duas pautas: o LilyPond ainda não calculou o espaçamento e **cai**. É o que `captura-entre-pautas?` evita.
- Um grob pode ter sido apagado antes do `finalize`. `captura-vivo?` confere isso; sem ele, a leitura da propriedade falha.
- O LilyPond cria acidente também para a nota que chega ligada, e só o apaga depois de quebrar as linhas. Por isso `impresso` olha a ligadura (`'tie`).
- Barra de colcheia numa mínima ou semínima é sempre de trêmulo, mesmo com `gap-count` zero.

## Critérios

| # | Comando (na raiz do projeto) | Resultado esperado | Hoje |
|---|---|---|---|
| 1 | `.venv/bin/python -m pytest -q testes/test_correcao_02.py` | `4 passed`, nenhum `failed` nem `skipped` | falha: o arquivo de teste ainda não existe; com ele e sem a correção, 4 falham |
| 2 | `.venv/bin/python -m pytest -q` | `77 passed`, nenhum `failed` nem `skipped` | passa, com 73 testes |
| 3 | `.venv/bin/python docs/planos/correcoes/regua/conferir_regua.py 2` | a última linha é `REGUA DO PASSO 02: OK` | passa: a régua é a mesma do passo anterior |
| 4 | `head -1 testes/ly/01-contrato.eventos.jsonl` | a linha contém `"formato":3` | falha: `"formato":2` |

O critério 3 converte as 50 peças e demora cerca de 2 minutos.

## Efeito na régua

- Muda: nenhum campo. Este passo só prepara os seguintes; a régua tem de ficar **igual** à do passo anterior.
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
