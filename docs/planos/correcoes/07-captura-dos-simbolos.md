# 07 - A captura diz quais outros símbolos foram impressos

## Objetivo

Dinâmicas, grampos, textos, ligaduras, pedais, números de quiáltera e os demais símbolos chegam ao Python com instante, pauta e fim exatos. É a base dos passos 08 a 15; sozinho, não muda o MusicXML.

## Antes de começar

- O passo 06 está pronto: `.venv/bin/python -m pytest -q testes/test_correcao_06.py` passa.
- `git diff --stat` não mostra nada: o passo anterior já teve o seu commit.

## Arquivos

- `conversor/eventos.py` (alterar)
- `ly/captura.ly` (alterar)
- `testes/test_correcao_07.py` (criar)
- `docs/passos/01-formato-eventos.md` (alterar)
- `testes/ly/01-contrato.eventos.jsonl` (alterar): gerado de novo por comando

## O que fazer

Hoje a captura ouve os **eventos** da música (`\p`, `\<`...). Isso falha quando o evento está fora de uma
voz (um contexto `Dynamics`), quando a partitura esconde o símbolo e quando ele começa onde não há nota.
O objeto impresso resolve os três casos: só existe se for visível e sabe onde começa e onde termina.

Como no passo 02, o exemplo do contrato muda e o arquivo esperado é gerado de novo.

O código exato está abaixo. Ele já foi testado nesta ordem, então não é preciso adaptar nada. Há um comando
que grava os arquivos novos e aplica os blocos `diff` deste documento:

```bash
.venv/bin/python docs/planos/correcoes/aplicar.py 7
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
index f0b29e9..576eb8e 100644
--- a/conversor/eventos.py
+++ b/conversor/eventos.py
@@ -10,7 +10,7 @@ from dataclasses import dataclass, field
 from fractions import Fraction
 from pathlib import Path
 
-FORMATOS = (1, 2, 3)    # 2: linhas de notação (passo 18); 3: linhas `cabeca`
+FORMATOS = (1, 2, 3)    # 2: linhas de notação (passo 18); 3: `cabeca` e `simbolo`
 
 ZERO = Fraction(0)
 # Maior distância entre o fim de uma nota ligada e o acorde de destino na mesma voz (um arpejo
@@ -44,6 +44,24 @@ class Cabeca:
     fig: int = 2
 
 
+@dataclass(slots=True)
+class Simbolo:
+    """Um símbolo impresso que não é nota (nome do grob do LilyPond)."""
+    nome: str
+    t: Fraction
+    g: Fraction
+    pauta: int           # 0: fora das pautas (contexto `Dynamics` ou a partitura toda)
+    voz: int
+    fim: Fraction | None
+    fimg: Fraction
+    texto: str
+    lado: int            # 1 acima, -1 abaixo, 0 sem indicação
+    cresce: int          # grampo: 1 crescendo, -1 diminuendo
+    bpm: object
+    unidade: dict | None
+    numero: int = 0      # quiáltera: o número impresso; oitava: 1 (8va), -1 (8vb), 2 (15ma)...
+
+
 @dataclass(slots=True)
 class Figura:
     fig: int             # log: 0 semibreve, 2 semínima, -1 breve
@@ -191,6 +209,7 @@ class Partitura:
     estilos_formula: dict[int, list[tuple]] = field(default_factory=dict)  # pauta -> [(t, estilo)]
     metadados: dict = field(default_factory=dict)
     cabecas: dict[int, Cabeca] = field(default_factory=dict)   # número da nota -> impressão
+    simbolos: list[Simbolo] = field(default_factory=list)
 
 
 def _fr(x):
@@ -299,6 +318,11 @@ def ler_linhas(linhas) -> list[Partitura]:
         elif tipo == "cabeca":
             da(p).cabecas[e["n"]] = Cabeca(e["acidente"], e["cautela"], e["haste"], e["feixe"],
                                            tuple(e["barras"]), e["vao"], e["tremolo"])
+        elif tipo == "simbolo":
+            da(p).simbolos.append(Simbolo(
+                e["nome"], _fr(e["t"]), _fr(e["g"]), e["pauta"], e["voz"],
+                None if e["fim"] is None else _fr(e["fim"]), _fr(e["fimg"]), e["texto"],
+                e["lado"], e["cresce"], e["bpm"], e["unidade"], e["numero"]))
         elif tipo == "fim":
             da(p).fim = _fr(e["t"])
         elif tipo == "aviso":
```

### `ly/captura.ly` (alterar)

```diff
diff --git a/ly/captura.ly b/ly/captura.ly
index b77f8ed..f481d6e 100644
--- a/ly/captura.ly
+++ b/ly/captura.ly
@@ -105,6 +105,7 @@
 % `cabeca`, emitida no fim, usa o mesmo número para dizer como a nota foi impressa.
 #(define captura-n-nota 0)
 #(define captura-notas (make-hash-table))
+#(define captura-vozes (make-hash-table))   % contexto `Voice` -> número da voz
 % De contexto `Staff` para número da pauta. O engraver de pauta (passo 04)
 % registra aqui; a voz consulta na hora do evento (segue o `\change Staff`).
 % Pautas que não são `Staff` (RhythmicStaff, TabStaff...) não entram: a voz
@@ -141,6 +142,16 @@
          #t
          #f)))
 
+% Dedilhado escrito dentro do acorde (`<c-1 e-3>`).
+#(define (captura-dedos ev)
+   (let ((arts (ly:event-property ev 'articulations '())))
+     (filter-map (lambda (a)
+                   (let ((c (ly:event-property a 'class)))
+                     (and (list? c) (memq 'fingering-event c)
+                          (let ((d (ly:event-property a 'digit #f)) (x (ly:event-property a 'text #f)))
+                            (cond (d (format #f "~a" d)) (x (captura-texto x)) (else #f))))))
+                 (if (list? arts) arts '()))))
+
 #(define (captura-numerar-nota ev)
    (set! captura-n-nota (1+ captura-n-nota))
    (hashq-set! captura-notas ev captura-n-nota)
@@ -167,6 +178,7 @@
                                                     (alt . ,(fracao (ly:pitch-alteration pitch))))))
                                 (midi . ,(+ 60 (ly:pitch-semitones pitch))))
                               (captura-duracao-campos dur)
+                              `((dedos . ,(captura-dedos ev)))
                               `((lig . ,(if (or lig-acorde (captura-tem-ligadura? ev)) #t #f))))))
            ;; `barra` só aparece como true, na apojatura cortada
            ;; (`\acciaccatura`, `\slashedGrace`); ver passo 01.
@@ -248,6 +260,7 @@
 % `tie-event` do acorde chega depois das notas, solto na voz.
 #(define (captura-voz ctx)
    (set! captura-n-voz (1+ captura-n-voz))
+   (hashq-set! captura-vozes ctx captura-n-voz)
    (let ((voz captura-n-voz)
          (notas '())
          (lig-acorde #f))
@@ -463,6 +476,61 @@
                    (vao . ,(if feixe (max (ly:grob-property feixe 'gap-count 0) (if sem-colchete 1 0)) 0))
                    (tremolo . ,(if (captura-vivo? trem) (ly:grob-property trem 'flag-count 0) 0)))))))
 
+% Correção 07: os símbolos que não são notas, como impressos: instante, pauta e fim exatos.
+#(define captura-simbolos
+   '(DynamicText Hairpin DynamicTextSpanner TextScript MetronomeMark TextMark RehearsalMark SectionLabel
+     JumpScript SegnoMark CodaMark TrillSpanner Slur PhrasingSlur TupletNumber SustainPedal
+     SostenutoPedal UnaCordaPedal PianoPedalBracket OttavaBracket TimeSignature Rest
+     MultiMeasureRestText Script))
+
+#(define (captura-visivel? g)
+   (and (ly:grob-property-data g 'stencil) (not (eq? #t (ly:grob-property-data g 'transparent)))))
+
+#(define (captura-quando item)
+   (let* ((col (and (ly:grob? item) (ly:item-get-column item)))
+          (w (and (ly:grob? col) (ly:grob-property col 'when #f))))
+     (if (ly:moment? w) (fracao (ly:moment-main w)) 'null)))
+#(define (captura-quando-graca item)
+   (let* ((col (and (ly:grob? item) (ly:item-get-column item)))
+          (w (and (ly:grob? col) (ly:grob-property col 'when #f))))
+     (if (ly:moment? w) (fracao (ly:moment-grace w)) "0")))
+
+#(define (emitir-pausa-escondida p s)
+   (emitir `((tipo . "simbolo") (p . ,p) (nome . "Rest") (t . ,(fracao (list-ref s 2)))
+             (g . ,(fracao (list-ref s 3))) (pauta . ,(list-ref s 4)) (voz . ,(list-ref s 5))
+             (fim . null) (fimg . "0") (texto . "") (lado . 0) (numero . 0) (cresce . 0)
+             (bpm . null) (unidade . null))))
+
+% `s` é a lista (nome grob t g pauta voz).
+#(define (emitir-simbolo p s)
+   (let* ((nome (car s)) (g (cadr s)) (ev (event-cause g))
+          (prop (lambda (x) (if ev (ly:event-property ev x #f) #f)))
+          (texto (case nome ((MetronomeMark) (prop 'text))
+                   ((Script) (let ((a (prop 'articulation-type))) (and a (format #f "~a" a))))
+                   (else (ly:grob-property g 'text #f))))
+          ;; Com `tempoHideNote` a marca só vale para o MIDI: o texto impresso não tem o `=`.
+          (bpm (and (eq? nome 'MetronomeMark)
+                    (string-index (captura-texto (ly:grob-property g 'text "")) #\=)
+                    (prop 'metronome-count))) (unidade (prop 'tempo-unit)) (dir (prop 'direction))
+          (numero (case nome ((TupletNumber) (prop 'denominator)) ((OttavaBracket) (prop 'ottava-number))
+                    (else #f))))
+     ;; Só o que se vê; das pausas, ao contrário, só as escondidas (`\override Rest.stencil = ##f`).
+     (if (if (eq? nome 'Rest) (not (captura-visivel? g)) (captura-visivel? g))
+         (emitir `((tipo . "simbolo") (p . ,p) (nome . ,(symbol->string nome))
+                   (t . ,(fracao (list-ref s 2))) (g . ,(fracao (list-ref s 3)))
+                   (pauta . ,(list-ref s 4)) (voz . ,(list-ref s 5))
+                   (fim . ,(if (ly:spanner? g) (captura-quando (ly:spanner-bound g RIGHT)) 'null))
+                   (fimg . ,(if (ly:spanner? g) (captura-quando-graca (ly:spanner-bound g RIGHT)) "0"))
+                   (texto . ,(if texto (captura-texto texto) ""))
+                   (lado . ,(if (number? dir) dir 0))
+                   (numero . ,(if (number? numero) numero 0))
+                   (cresce . ,(if (eq? nome 'Hairpin) (ly:grob-property g 'grow-direction 0) 0))
+                   (bpm . ,(cond ((pair? bpm) (list (car bpm) (cdr bpm))) ((number? bpm) bpm) (else 'null)))
+                   (unidade . ,(if (ly:duration? unidade)
+                                   (objeto `((fig . ,(ly:duration-log unidade))
+                                             (pontos . ,(ly:duration-dot-count unidade))))
+                                   'null)))))))
+
 % Engraver de Score: partitura/fim (passo 02), zeramento dos contadores
 % (passo 03) e a parte de tempo (passo 04): `compasso`, `formula`, `barra`,
 % `repeticao` e os ouvintes de `volta`, `rep-inicio` e `rep-fim`.
@@ -474,10 +542,23 @@
          (pos-ant #f)
          (formula-ant #f)
          (metadados-emitidos #f)
-         (cabecas '()))
+         (cabecas '())
+         (simbolos '()))
      (make-engraver
       (acknowledgers
-       ((note-head-interface eng grob fonte) (set! cabecas (cons grob cabecas))))
+       ((note-head-interface eng grob fonte) (set! cabecas (cons grob cabecas)))
+       ((grob-interface eng grob fonte)
+        (if (memq (grob::name grob) captura-simbolos)
+            (let* ((fc (ly:translator-context fonte))
+                   (mom (ly:context-current-moment ctx))
+                   (st (and fc (ly:context-find fc 'Staff))) (vc (and fc (ly:context-find fc 'Voice))))
+              ;; Sinal de nota sai na linha `articulacao`; aqui, só o escrito fora de uma `Voice`.
+              (if (not (and vc (hashq-ref captura-vozes vc #f) (eq? (grob::name grob) 'Script)))
+                  (set! simbolos
+                        (cons (list (grob::name grob) grob (ly:moment-main mom) (ly:moment-grace mom)
+                                    (if st (hashq-ref captura-pautas st 0) 0)
+                                    (if vc (hashq-ref captura-vozes vc 0) 0))
+                              simbolos)))))))
       ((initialize eng)
        (set! captura-n-voz 0)
        (set! captura-n-pauta 0)
@@ -485,6 +566,7 @@
        (set! captura-vistos (make-hash-table))
        (set! captura-n-nota 0)
        (set! captura-notas (make-hash-table))
+       (set! captura-vozes (make-hash-table))
        (emitir `((tipo . "partitura") (p . ,p)
                  (so_midi . ,(eq? #t (ly:context-property ctx 'capturaSoMidi #f))))))
       (listeners
@@ -556,6 +638,11 @@
       ((finalize eng)
        (let ((feixes (make-hash-table)))
          (for-each (lambda (g) (if (captura-vivo? g) (emitir-cabeca p g feixes))) (reverse cabecas)))
+       (for-each (lambda (s)
+                   (cond ((captura-vivo? (cadr s)) (emitir-simbolo p s))
+                         ;; Pausas iguais em duas vozes: o LilyPond desenha uma e apaga as outras.
+                         ((eq? (car s) 'Rest) (emitir-pausa-escondida p s))))
+                 (reverse simbolos))
        (emitir `((tipo . "fim") (p . ,p)
                  (t . ,(fracao (ly:moment-main (ly:context-current-moment ctx))))))))))
 
```

### `testes/test_correcao_07.py` (criar)

```python
"""Correção 07: a captura diz quais símbolos foram impressos, e onde."""
from fractions import Fraction as F

import pytest

from conftest import partitura_de, piano


def simbolos(texto, tmp, *nomes):
    return [s for s in partitura_de(texto, tmp).simbolos if s.nome in nomes]


@pytest.mark.lilypond
def test_dinamica_e_grampo(tmp_path):
    achados = simbolos(piano("c'4\\p d'\\< e' f'\\! | c'1", "c1 | c1"), tmp_path, "DynamicText", "Hairpin")
    p, grampo = sorted(achados, key=lambda s: s.t)
    assert (p.nome, p.texto, p.t, p.pauta) == ("DynamicText", "p", F(0), 1)
    assert (grampo.cresce, grampo.t, grampo.fim) == (1, F(1, 4), F(3, 4))


@pytest.mark.lilypond
def test_contexto_dynamics_fica_fora_das_pautas(tmp_path):
    s, = simbolos(piano("c'1", "c1", "\\new Dynamics { s2 s2\\f }"), tmp_path, "DynamicText")
    assert (s.texto, s.t, s.pauta) == ("f", F(1, 2), 0)


@pytest.mark.lilypond
def test_o_que_foi_escondido_nao_sai(tmp_path):
    musica = ("\\once \\omit DynamicText c'2\\f \\once \\hide TextScript d'^\"a\" | "
              "\\once \\override Score.MetronomeMark.stencil = ##f \\tempo 4 = 90 c'1")
    assert not simbolos(piano(musica, "c1 | c1"), tmp_path, "DynamicText", "TextScript", "MetronomeMark")


@pytest.mark.lilypond
def test_das_pausas_so_saem_as_escondidas(tmp_path):
    s, = simbolos(piano("r2 \\once \\omit Rest r2", "c1"), tmp_path, "Rest")
    assert s.t == F(1, 2)


@pytest.mark.lilypond
def test_numero_da_quialtera_e_andamento(tmp_path):
    texto = piano("\\tempo \"Lento\" 4. = 60 \\tuplet 3/2 { c'8 d' e' } c'4 c'2", "c1")
    ps = partitura_de(texto, tmp_path)
    por_nome = {s.nome: s for s in ps.simbolos}
    assert por_nome["TupletNumber"].numero == 3
    marca = por_nome["MetronomeMark"]
    assert marca.texto.startswith("Lento") and marca.bpm == 60 and marca.unidade == {"fig": 2, "pontos": 1}
```

### `docs/passos/01-formato-eventos.md` (alterar)

```diff
diff --git a/docs/passos/01-formato-eventos.md b/docs/passos/01-formato-eventos.md
index faefbd3..03abbe4 100644
--- a/docs/passos/01-formato-eventos.md
+++ b/docs/passos/01-formato-eventos.md
@@ -226,6 +226,25 @@ linha `cabeca` por nota, com o mesmo `n`, dizendo como o LilyPond a imprimiu:
 - `vao`: maior que `0` quando a barra é de trêmulo entre duas notas (`\repeat tremolo`).
 - `tremolo`: quantos traços a haste tem (`c4:16` tem 2).
 
+### Outros símbolos impressos (formato 3, correção 07)
+
+Toda linha `nota` ganha também `dedos`: a lista do dedilhado escrito dentro do acorde (`<c-1 e-3>`).
+Antes do `fim` sai uma linha `simbolo` por símbolo impresso que não é nota:
+
+```json
+{"tipo":"simbolo","p":1,"nome":"Hairpin","t":"1/4","g":"0","pauta":1,"voz":1,"fim":"3/4","fimg":"0","texto":"","lado":0,"numero":0,"cresce":1,"bpm":null,"unidade":null}
+```
+
+- `nome`: o do objeto gráfico do LilyPond (`DynamicText`, `Hairpin`, `Slur`, `MetronomeMark`...; a lista
+  está em `captura-simbolos`). Só saem os visíveis: o que a partitura esconde com `\omit`, `\hide` ou
+  `stencil = ##f` fica de fora. Com as pausas é o contrário: `Rest` só sai quando está escondida.
+- `t`, `g`: onde começa. `fim`, `fimg`: onde termina, ou `null` no que não se estende.
+- `pauta`: `0` quando o símbolo não é de uma pauta (contexto `Dynamics`, ou a partitura toda).
+- `texto`: o texto impresso; em `Script`, o nome da articulação. `lado`: `1` acima, `-1` abaixo, `0`
+  sem indicação na partitura.
+- `numero`: o número da quiáltera, ou as oitavas do `\ottava` (`1` 8va, `-1` 8vb, `2` 15ma).
+- `cresce`: `1` crescendo, `-1` diminuendo. `bpm` e `unidade`: só no andamento com metrônomo.
+
 ### Avisos
 
 ```json
```

## Armadilhas

- Leia `stencil` e `transparent` com `ly:grob-property-data`, e nunca com `ly:grob-property`: a segunda **calcula** o desenho antes da hora e trava ou derruba o LilyPond.
- `Rest` é o contrário dos outros: só interessa a pausa **escondida**, porque as visíveis já saem como eventos.
- `Script` (staccato, fermata) só sai quando está fora de uma voz; dentro dela já sai como `articulacao`. Confira pela tabela `captura-vozes`: um contexto `Dynamics` também responde ao nome `Voice`.
- `tempoHideNote` deixa o metrônomo só para o MIDI. O sinal de que ele foi impresso é o `=` no texto.

## Critérios

| # | Comando (na raiz do projeto) | Resultado esperado | Hoje |
|---|---|---|---|
| 1 | `.venv/bin/python -m pytest -q testes/test_correcao_07.py` | `5 passed`, nenhum `failed` nem `skipped` | falha: o arquivo de teste ainda não existe; com ele e sem a correção, 5 falham |
| 2 | `.venv/bin/python -m pytest -q` | `95 passed`, nenhum `failed` nem `skipped` | passa, com 90 testes |
| 3 | `.venv/bin/python docs/planos/correcoes/regua/conferir_regua.py 7` | a última linha é `REGUA DO PASSO 07: OK` | passa: a régua é a mesma do passo anterior |
| 4 | `head -1 testes/ly/01-contrato.eventos.jsonl` | a linha contém `"formato":3` | passa (não pode mudar) |
| 5 | `grep -c '"dedos":' testes/ly/01-contrato.eventos.jsonl` | `7` | falha: `0` |

O critério 3 converte as 50 peças e demora cerca de 2 minutos.

## Efeito na régua

- Muda: nenhum campo. Este passo só prepara os seguintes; a régua tem de ficar **igual** à do passo anterior.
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
