# 10 - Articulações, ornamentos e fermatas

## Objetivo

Staccatos, acentos, fermatas e ornamentos vão para a nota certa, inclusive os escritos dentro do acorde, em pausas e fora das vozes.

## Antes de começar

- O passo 09 está pronto: `.venv/bin/python -m pytest -q testes/test_correcao_09.py` passa.
- `git diff --stat` não mostra nada: o passo anterior já teve o seu commit.

## Arquivos

- `conversor/direcoes.py` (alterar)
- `conversor/eventos.py` (alterar)
- `ly/captura.ly` (alterar)
- `testes/test_correcao_10.py` (criar)

## O que fazer

São cinco casos que hoje se perdem:

- sinal dentro do acorde (`<c-. e>`): o LilyPond não o entrega aos ouvintes da voz, então a captura o busca
  em `articulations` de cada nota;
- fermata numa pausa de compasso (`R1\fermata`): é um evento diferente, o `multi-measure-articulation-event`;
- sinal num espaço (`s4->`) enquanto outra voz tem a nota: hoje vai para a próxima nota da voz, no lugar
  errado. Agora vai para a nota que começa **no mesmo instante** na mesma pauta;
- ornamento escrito como desenho no texto (`\musicglyph "scripts.turn"`);
- trinado com linha (`\startTrillSpan`).

O código exato está abaixo. Ele já foi testado nesta ordem, então não é preciso adaptar nada. Há um comando
que grava os arquivos novos e aplica os blocos `diff` deste documento:

```bash
.venv/bin/python docs/planos/correcoes/aplicar.py 10
```

Também pode ser feito à mão, com `Write` e `Edit`; o resultado tem de ser o mesmo. Depois leia o
`git diff` e confira que ele faz o que está descrito acima.

### `conversor/direcoes.py` (alterar)

```diff
diff --git a/conversor/direcoes.py b/conversor/direcoes.py
index bb6c0ff..7f4070d 100644
--- a/conversor/direcoes.py
+++ b/conversor/direcoes.py
@@ -1,4 +1,4 @@
-"""Dinâmicas, textos, andamentos e saltos, postos no MusicXML pronto.
+"""Dinâmicas, textos, andamentos, trinados e saltos, postos no MusicXML pronto.
 
 Cada símbolo impresso pelo LilyPond (linha `simbolo` da captura) vira uma `<direction>` no instante
 exato dele, mesmo quando não há nota ali (um `s4\\f` ou um contexto `\\new Dynamics`).
@@ -7,10 +7,18 @@ import re
 from bisect import bisect_right
 from fractions import Fraction
 
+from .impressao import _notacoes
 from .notacao import DINAMICAS
 
-# Glifo escrito como texto (`\\markup { \\musicglyph "scripts.segno" }`): vira <direction>.
-MARCAS = {"scripts.segno": "segno", "scripts.coda": "coda"}
+# Glifo escrito como texto (`\\markup { \\musicglyph "scripts.turn" }`): vira sinal na nota.
+GLIFOS = {"scripts.turn": "turn", "scripts.trill": "trill-mark", "scripts.prall": "inverted-mordent",
+          "scripts.mordent": "mordent", "scripts.ufermata": "fermata", "scripts.dfermata": "fermata",
+          "scripts.sforzato": "accent"}
+# Sinal escrito fora das vozes (num contexto `Dynamics`): nome do LilyPond -> elemento.
+SINAIS = {"accent": "accent", "staccato": "staccato", "tenuto": "tenuto", "marcato": "strong-accent",
+          "fermata": "fermata", "trill": "trill-mark", "prall": "inverted-mordent", "mordent": "mordent",
+          "turn": "turn"}
+MARCAS = {"scripts.segno": "segno", "scripts.coda": "coda"}      # viram <direction>
 GLIFO = re.compile(r"\b(?:scripts|accidentals|noteheads|rests|flags|clefs|dots|pedal|timesig)\.[\w.]+")
 TEXTOS = {"DynamicText", "DynamicTextSpanner", "TextScript", "MetronomeMark", "TextMark", "RehearsalMark",
           "SectionLabel", "JumpScript", "SostenutoPedal", "UnaCordaPedal", "MultiMeasureRestText"}
@@ -31,6 +39,7 @@ class Lugar:
         self.parte = next(raiz.iter("part"))
         self.compassos = self.parte.findall("measure")
         self.medidas = medidas
+        self.pautas = sorted({int(n.findtext("staff", "1")) for n in self.parte.iter("note")})
         self.inicios = [md.t0 for md in medidas]
         self.divisoes = int(next(raiz.iter("divisions")).text) * 4      # por semibreve
 
@@ -90,6 +99,21 @@ class Lugar:
         return max((q for q, nota in self.notas(i) if nota.findtext("staff", "1") == str(pauta)),
                    default=self.inicios[i])
 
+    def nota_em(self, t, pauta, parada=False, pausa=False):
+        """A nota da pauta em `t`; com `parada`, na falta dela, a última que começa antes. Com
+        `pausa`, uma pausa também serve."""
+        ultima = None
+        for i in (self.indice(t), self.indice(t, True)):
+            for instante, nota in self.notas(i):
+                if nota.find("grace") is not None or nota.findtext("staff", "1") != str(pauta) \
+                        or (nota.find("rest") is not None and not pausa):
+                    continue
+                if instante == t:
+                    return nota
+                if instante < t and (ultima is None or instante > ultima[0]):
+                    ultima = (instante, nota)
+        return ultima[1] if parada and ultima else None
+
 
 def _direcao(lugar, lado):
     return lugar.parte.makeelement("direction", {"placement": lado})
@@ -107,10 +131,15 @@ def aplicar(raiz, ps, medidas, pauta_xml):
         pauta = pauta_xml.get(s.pauta, 1)
         if s.nome == "Hairpin":
             _grampo(lugar, s, pauta, abertos, ps.fim)
+        elif s.nome == "TrillSpanner":
+            _trinado(lugar, s, pauta)
         elif s.nome in ("SegnoMark", "CodaMark"):
             d = _direcao(lugar, "above")
             _el(_el(d, "direction-type"), "segno" if s.nome == "SegnoMark" else "coda")
             lugar.inserir(s.t, pauta, d)
+        elif s.nome == "Script":
+            if s.texto in SINAIS:
+                _sinal(lugar, s, pauta, SINAIS[s.texto])
         elif s.nome in TEXTOS:
             _texto(lugar, s, pauta)
 
@@ -123,6 +152,8 @@ def _texto(lugar, s, pauta):
             _el(_el(d, "direction-type"), MARCAS[glifo])
             no_fim = s.t >= lugar.medidas[-1].t1
             lugar.inserir(lugar.ultima(s.t, pauta) if no_fim else s.t, pauta, d)
+        elif glifo in GLIFOS:
+            _sinal(lugar, s, pauta, GLIFOS[glifo])
     texto = " ".join(GLIFO.sub(" ", texto).split())
     dinamica = s.nome in ("DynamicText", "DynamicTextSpanner")
     embaixo = dinamica or s.nome in ("TextScript", "MultiMeasureRestText")
@@ -147,6 +178,28 @@ def _texto(lugar, s, pauta):
         lugar.inserir(lugar.ultima(s.t, pauta) if no_fim else s.t, pauta, d)
 
 
+def _sinal(lugar, s, pauta, sinal):
+    """Põe `<sinal>` nas notas debaixo do símbolo."""
+    articulacao = sinal in ("accent", "staccato", "tenuto", "strong-accent")
+    grupo = None if sinal == "fermata" else "articulations" if articulacao else "ornaments"
+    for nota in _alvos(lugar, s, pauta):
+        alvo = _notacoes(nota, grupo)
+        if alvo.find(sinal) is None:
+            _el(alvo, sinal)
+
+
+def _alvos(lugar, s, pauta):
+    """As notas que levam um sinal escrito como texto."""
+    if s.t >= lugar.medidas[-1].t1:                 # sobre a barra final: a última nota de cada pauta
+        achadas = [lugar.nota_em(s.t, p, parada=True) for p in lugar.pautas]
+    elif s.pauta:
+        nota = lugar.nota_em(s.t, pauta)
+        achadas = [nota if nota is not None else lugar.nota_em(s.t, pauta, pausa=True)]
+    else:                                           # entre as pautas: a primeira que tem nota ali
+        achadas = [n for p in lugar.pautas if (n := lugar.nota_em(s.t, p)) is not None][:1]
+    return [n for n in achadas if n is not None]
+
+
 def _grampo(lugar, s, pauta, abertos, fim_da_peca):
     fim = s.fim if s.fim is not None else fim_da_peca
     if fim <= s.t:
@@ -157,3 +210,15 @@ def _grampo(lugar, s, pauta, abertos, fim_da_peca):
         d = _direcao(lugar, "above" if s.lado > 0 else "below")
         _el(_el(d, "direction-type"), "wedge", type=tipo, number=str(numero))
         lugar.inserir(t, pauta, d, fim=tipo == "stop")
+
+
+def _trinado(lugar, s, pauta):
+    ini = lugar.nota_em(s.t, pauta, parada=True)
+    fim = lugar.nota_em(s.fim, pauta, parada=True) if s.fim is not None else None
+    if ini is None:
+        return
+    orn = _notacoes(ini, "ornaments")
+    if orn.find("trill-mark") is None:
+        _el(orn, "trill-mark")
+    _el(orn, "wavy-line", type="start", number="1")
+    _el(_notacoes(fim if fim is not None else ini, "ornaments"), "wavy-line", type="stop", number="1")
```

### `conversor/eventos.py` (alterar)

```diff
diff --git a/conversor/eventos.py b/conversor/eventos.py
index 576eb8e..2c2a53d 100644
--- a/conversor/eventos.py
+++ b/conversor/eventos.py
@@ -402,16 +402,17 @@ def _montar_acordes(ps, linhas):
 
 def _decorar(ps, linhas):
     """Pendura articulações, dedilhado e textos no acorde da mesma voz, no mesmo `(t, g)`; sem
-    acorde ali (pausa, espaço), vão para o primeiro acorde de notas que começa depois."""
-    por_voz = {}
+    acorde ali (a voz tem um espaço), vão para o de outra voz da mesma pauta que comece junto."""
+    por_instante = defaultdict(list)
     for voz in ps.vozes.values():
-        por_voz[voz.voz] = sorted((a for a in voz.acordes if a.alturas),
-                                  key=lambda a: (a.t, a.g))
+        for a in voz.acordes:
+            por_instante[(a.t, a.g)].append(a)
     for e in linhas:
-        acordes = por_voz.get(e["voz"], [])
-        t, g = _fr(e["t"]), _fr(e["g"])
-        alvo = next((a for a in acordes if (a.t, a.g) >= (t, g)), None)
-        if alvo is None:
+        # Primeiro a própria voz, depois a própria pauta; nota antes de pausa.
+        alvo = min(por_instante.get((_fr(e["t"]), _fr(e["g"])), []), default=None,
+                   key=lambda a: (a.voz != e["voz"], a.pauta != e["pauta"], not a.alturas))
+        if alvo is None or (alvo.voz != e["voz"] and alvo.pauta != e["pauta"] and e["pauta"]):
+            ps.avisos.append(f"{e['tipo']} sem nota nem pausa no instante, ignorado (c={e['c']})")
             continue
         if e["tipo"] == "articulacao":
             if e["nome"] not in alvo.art:
```

### `ly/captura.ly` (alterar)

```diff
diff --git a/ly/captura.ly b/ly/captura.ly
index f481d6e..287d79e 100644
--- a/ly/captura.ly
+++ b/ly/captura.ly
@@ -142,6 +142,16 @@
          #t
          #f)))
 
+% Sinais escritos dentro do acorde (`<d-. a'>`) não chegam aos ouvintes da voz.
+#(define (emitir-sinais-de-dentro ctx voz ev)
+   (let ((arts (ly:event-property ev 'articulations '())))
+     (for-each (lambda (a)
+                 (let ((c (ly:event-property a 'class)))
+                   (if (and (list? c) (memq 'articulation-event c))
+                       (emitir-marca ctx voz "articulacao"
+                                     `((nome . ,(captura-texto (ly:event-property a 'articulation-type))))))))
+               (if (list? arts) arts '()))))
+
 % Dedilhado escrito dentro do acorde (`<c-1 e-3>`).
 #(define (captura-dedos ev)
    (let ((arts (ly:event-property ev 'articulations '())))
@@ -273,13 +283,16 @@
       (listeners
        ((note-event eng ev) (set! notas (cons ev notas)))
        ((tie-event eng ev) (set! lig-acorde #t))
-       ((rest-event eng ev) (emitir-pausa ctx voz ev))
+       ((rest-event eng ev) (emitir-pausa ctx voz ev) (emitir-sinais-de-dentro ctx voz ev))
        ((multi-measure-rest-event eng ev) (emitir-pausa-compasso ctx voz ev))
        ((tuplet-span-event eng ev) (emitir-quialtera ctx voz ev))
        ;; Passo 18: notação (articulações, dinâmica, ligaduras de expressão, pedal...).
        ((articulation-event eng ev)
         (emitir-marca ctx voz "articulacao"
                       `((nome . ,(captura-texto (ly:event-property ev 'articulation-type))))))
+       ((multi-measure-articulation-event eng ev)      ; fermata numa pausa de compasso
+        (emitir-marca ctx voz "articulacao"
+                      `((nome . ,(captura-texto (ly:event-property ev 'articulation-type))))))
        ((arpeggio-event eng ev) (emitir-marca ctx voz "articulacao" '((nome . "arpeggio"))))
        ((fingering-event eng ev)
         (emitir-marca ctx voz "dedo" `((digito . ,(ly:event-property ev 'digit)))))
@@ -308,7 +321,8 @@
         (if (= (ly:event-property ev 'span-direction) -1)
             (captura-aviso ctx "tremolo escrito como notas simples"))))
       ((stop-translation-timestep eng)
-       (for-each (lambda (ev) (emitir-nota ctx voz ev lig-acorde)) (reverse notas))
+       (for-each (lambda (ev) (emitir-nota ctx voz ev lig-acorde) (emitir-sinais-de-dentro ctx voz ev))
+                 (reverse notas))
        (set! notas '())
        (set! lig-acorde #f)))))
 
```

### `testes/test_correcao_10.py` (criar)

```python
"""Correção 10: articulações, ornamentos e fermatas."""
import pytest

from conftest import piano, xml_de


def com(raiz, sinal):
    """Os nomes das notas que levam o sinal (`R`: pausa)."""
    return [n.findtext("pitch/step") or "R" for n in raiz.iter("note") if n.find(f"notations//{sinal}") is not None]


@pytest.mark.lilypond
def test_sinal_dentro_do_acorde(tmp_path):
    raiz = xml_de(piano("<c'-. e'>2 <c' g'-> >2", "c1"), tmp_path)
    assert len(com(raiz, "staccato")) == 1 and len(com(raiz, "accent")) == 1


@pytest.mark.lilypond
def test_fermata_em_pausa(tmp_path):
    raiz = xml_de(piano("c'2 r2\\fermata | R1\\fermata", "c1 | c1"), tmp_path)
    assert com(raiz, "fermata") == ["R", "R"]


@pytest.mark.lilypond
def test_sinal_no_instante_exato(tmp_path):
    raiz = xml_de(piano("<< { c''4 d'' e'' f'' } \\\\ { s4 s-> s s } >>", "c1"), tmp_path)
    assert com(raiz, "accent") == ["D"]


@pytest.mark.lilypond
def test_glifo_escrito_como_texto(tmp_path):
    raiz = xml_de(piano("c'4 d'^\\markup { \\musicglyph \"scripts.turn\" } e' f'", "c1"), tmp_path)
    assert com(raiz, "turn") == ["D"] and not list(raiz.iter("words"))


@pytest.mark.lilypond
def test_trinado_com_linha(tmp_path):
    raiz = xml_de(piano("c''2\\startTrillSpan d''4\\stopTrillSpan e''", "c1"), tmp_path)
    assert com(raiz, "trill-mark") == ["C"]
    assert [w.get("type") for w in raiz.iter("wavy-line")] == ["start", "stop"]


@pytest.mark.lilypond
def test_sinal_no_contexto_dynamics(tmp_path):
    raiz = xml_de(piano("c'2 d'", "c1", "\\new Dynamics \\with { \\consists \"Script_engraver\" } { s2 s2\\fermata }"), tmp_path)
    assert com(raiz, "fermata") == ["D"]
```

## Armadilhas

- Se não há nota nem pausa no instante, o sinal é ignorado **com aviso**. Não o empurre para a nota seguinte.
- Fermata vai direto em `<notations>`; articulação, em `<articulations>`; ornamento, em `<ornaments>`.

## Critérios

| # | Comando (na raiz do projeto) | Resultado esperado | Hoje |
|---|---|---|---|
| 1 | `.venv/bin/python -m pytest -q testes/test_correcao_10.py` | `6 passed`, nenhum `failed` nem `skipped` | falha: o arquivo de teste ainda não existe; com ele e sem a correção, 6 falham |
| 2 | `.venv/bin/python -m pytest -q` | `110 passed`, nenhum `failed` nem `skipped` | passa, com 104 testes |
| 3 | `.venv/bin/python docs/planos/correcoes/regua/conferir_regua.py 10` | a última linha é `REGUA DO PASSO 10: OK` | falha: `sinais=104` |

O critério 3 converte as 50 peças e demora cerca de 2 minutos.

## Efeito na régua

| Campo | Antes deste passo | Depois |
|---|---|---|
| `sinais` | 104 | 0 |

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
dedos=177
textos=0
avisos=9
feixes=279
```

</details>
