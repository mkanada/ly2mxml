# 18 - O que a prova final achou

## Objetivo

Corrigir os quatro defeitos que só apareceram nas 50 peças da prova final (passo 17).

## Antes de começar

- O passo 16 está pronto: `.venv/bin/python -m pytest -q` passa.
- A prova final rodou uma vez e reprovou em `repeticoes` (9) e `ligaduras` (18).

## Arquivos

- `conversor/direcoes.py` (alterar)
- `conversor/montagem.py` (alterar)
- `testes/test_correcao_18.py` (criar)

## O que fazer

1. **Notas depois do trinado (`\afterGrace`) no compasso errado.** A nota que enche o compasso e termina com
   apojaturas as jogava para o começo do compasso seguinte, e as do fim da peça se perdiam. Agora ficam no fim do
   compasso da nota, como impressas. Era isso que fazia as ligaduras terminarem no lugar errado.
2. **`\repeat volta 1` não é repetição.** Toca uma vez, e o LilyPond não desenha nada. `_uma_vez` acha esses
   pontos, e eles não viram barra nem partem o compasso.
3. **Barra com variante** (`.|:-|`): o que vem depois do `-` só diz como ela fica no fim da linha. A repetição
   de início se perdia.
4. **Fermata sobre a barra final** saía uma vez em cada pauta; na partitura há uma só.

O código é aplicado com `.venv/bin/python docs/planos/correcoes/aplicar.py 18`.

A régua também mudou neste passo (versão 2), porque tinha dois pontos cegos: aceitava a apojatura no compasso
errado e lia `.|:-|` como fim de repetição. Ela ficou **mais** exigente. Os números esperados dos passos 01 a
17 são da versão 1, e só com ela se repetem.

### `conversor/direcoes.py` (alterar)

```diff
diff --git a/conversor/direcoes.py b/conversor/direcoes.py
index 69e5a8a..ab3db3b 100644
--- a/conversor/direcoes.py
+++ b/conversor/direcoes.py
@@ -196,8 +196,8 @@ def _sinal(lugar, s, pauta, sinal):
 
 def _alvos(lugar, s, pauta):
     """As notas que levam um sinal escrito como texto."""
-    if s.t >= lugar.medidas[-1].t1:                 # sobre a barra final: a última nota de cada pauta
-        achadas = [lugar.nota_em(s.t, p, parada=True) for p in lugar.pautas]
+    if s.t >= lugar.medidas[-1].t1:                 # sobre a barra final: a última nota
+        achadas = [lugar.nota_em(s.t, pauta, parada=True)]
     elif s.pauta:
         nota = lugar.nota_em(s.t, pauta)
         achadas = [nota if nota is not None else lugar.nota_em(s.t, pauta, pausa=True)]
```

### `conversor/montagem.py` (alterar)

```diff
diff --git a/conversor/montagem.py b/conversor/montagem.py
index 51e171d..3fad182 100644
--- a/conversor/montagem.py
+++ b/conversor/montagem.py
@@ -105,7 +105,10 @@ def _compassos(m: Montagem):
     # MusicXML só tem repetição na barra, então o compasso é partido ali.
     barras = sorted({b.t for b in ps.barras if b.glifo not in ("", "|:", ":|:")})
     cortes_rep = {b.t for b in ps.barras if ":" in b.glifo}      # `\bar ":|:"` escrito à mão
+    uma_vez = _uma_vez(ps)
     for r in ps.repeticoes:
+        if r.t in uma_vez:
+            continue
         if r.tipo in ("rep-inicio", "rep-fim", "volta") or (
                 r.tipo == "repeticao" and any(c[0] in ("start-repeat", "end-repeat", "volta")
                                               for c in r.dados["cmds"])):
@@ -137,6 +140,21 @@ def _compassos(m: Montagem):
     return medidas
 
 
+def _uma_vez(ps):
+    """Os instantes em que começa ou termina um `\\repeat volta 1`: toca uma vez só, então não é
+    repetição, e o LilyPond não desenha a barra."""
+    pilha, achados, outros = [], set(), set()
+    for r in sorted((r for r in ps.repeticoes if r.tipo in ("rep-inicio", "rep-fim")),
+                    key=lambda r: (r.t, r.tipo == "rep-inicio")):
+        if r.tipo == "rep-inicio":
+            pilha.append(r.dados["vezes"])
+            vezes = pilha[-1]
+        else:
+            vezes = pilha.pop() if pilha else 2
+        (achados if vezes == 1 else outros).add(r.t)
+    return achados - outros
+
+
 def _numerar(medidas):
     """Número impresso: o `c` do LilyPond, com a anacruse inicial como 0.
 
@@ -523,7 +541,10 @@ def _repeticoes(m, ps, parte, por_medida, medidas, compasso_de):
     """
     inicios, fins, casas = {}, [], []     # inicios: t -> vezes
     abertas = []                           # casas abertas: (t, numeros, texto)
+    uma_vez = _uma_vez(ps)
     for r in ps.repeticoes:
+        if r.t in uma_vez:
+            continue
         if r.tipo == "rep-inicio":
             inicios.setdefault(r.t, r.dados["vezes"])
         elif r.tipo == "rep-fim":
@@ -553,9 +574,10 @@ def _repeticoes(m, ps, parte, por_medida, medidas, compasso_de):
                         break
     for b in ps.barras:
         # Repetição desenhada à mão (`\bar ":|:"`), sem \repeat.
-        if b.glifo.startswith(":"):
+        glifo = b.glifo.split("-")[0]           # `.|:-|`: o que vem depois do `-` é só o fim de linha
+        if glifo.startswith(":"):
             fins.append(b.t)
-        if b.glifo.endswith(":") and b.t < ps.fim:
+        if glifo.endswith(":") and b.t < ps.fim:
             inicios.setdefault(b.t, 2)
     for ini, numeros, _ in abertas:
         casas.append((ini, ps.fim, numeros))
@@ -611,7 +633,7 @@ def _posicionar_gracas(m, ps, acordes, medidas, compasso_de):
 
     A apojatura entra no instante `t` da nota principal da mesma voz. Sem nota principal ali
     (`\\afterGrace`, que cai dentro da nota anterior), entra depois do acorde da voz que contém
-    `t`, que é onde o MusicXML a põe (antes da nota seguinte); com aviso.
+    `t`, com aviso; se ele vai até a barra, ela fica no fim do compasso dele, como impressa.
     """
     resultado = {}
     principais = {}
@@ -624,7 +646,7 @@ def _posicionar_gracas(m, ps, acordes, medidas, compasso_de):
             continue
         if not a.alturas:
             continue
-        pos = a.t
+        pos, md = a.t, compasso_de(a.t)
         if (a.voz, a.t) not in principais:
             continente = next((x for x in ps.vozes[a.voz].acordes
                                if x.g == 0 and x.t < a.t < x.fim), None)
@@ -633,12 +655,8 @@ def _posicionar_gracas(m, ps, acordes, medidas, compasso_de):
                 # da voz (a pausa escondida é partida ali).
                 m.avisar(f"afterGrace sobre espaço (c={a.c}, t={a.t})")
             else:
-                pos = continente.fim
+                pos = min(continente.fim, md.t1)
                 m.avisar(f"afterGrace aproximada (c={a.c}, t={a.t})")
-                if pos >= ps.fim:
-                    m.avisar(f"apojatura no fim da peça descartada (c={a.c}, t={a.t})")
-                    continue
-        md = compasso_de(pos)
         resultado.setdefault(medidas.index(md), []).append((a, pos))
     return resultado
 
```

### `testes/test_correcao_18.py` (criar)

```python
"""Correção 18: o que a prova final achou."""
import pytest

from conftest import piano, xml_de


def repeticoes(raiz):
    return [(i, r.get("direction")) for i, c in enumerate(raiz.iter("measure"), 1) for r in c.iter("repeat")]


@pytest.mark.lilypond
def test_after_grace_fica_no_compasso_da_nota(tmp_path):
    raiz = xml_de(piano("\\afterGrace c''1( { b'16 c'' } | d''1)", "c1 | c1"), tmp_path)
    compassos = [[n.findtext("pitch/step") for n in c.iter("note") if n.findtext("staff") == "1"]
                 for c in raiz.iter("measure")]
    assert compassos == [["C", "B", "C"], ["D"]]


@pytest.mark.lilypond
def test_after_grace_no_fim_da_peca_nao_se_perde(tmp_path):
    raiz = xml_de(piano("c'1 | \\afterGrace c''1 { b'16 c'' }", "c1 | c1"), tmp_path)
    assert len([n for n in raiz.iter("note") if n.find("grace") is not None]) == 2


@pytest.mark.lilypond
def test_repeat_volta_1_nao_e_repeticao(tmp_path):
    raiz = xml_de(piano("c'1 | c'2 \\repeat volta 1 { c'2 | c'1 } | c'1", "c1 | c1 | c1 | c1"), tmp_path)
    assert repeticoes(raiz) == [] and len(list(raiz.iter("measure"))) == 4


@pytest.mark.lilypond
def test_glifo_de_repeticao_com_variante(tmp_path):
    raiz = xml_de(piano("c'1 | c'2 \\bar \".|:-|\" c'2 | c'1 \\bar \":|.\"", "c1 | c1 | c1"), tmp_path)
    assert [d for _, d in repeticoes(raiz)] == ["forward", "backward"]


@pytest.mark.lilypond
def test_fermata_sobre_a_barra_final_sai_uma_vez(tmp_path):
    raiz = xml_de(piano("c'1 | d'1 \\mark \\markup { \\musicglyph \"scripts.ufermata\" } \\bar \"|.\"",
                        "c1 | c1"), tmp_path)
    assert len(list(raiz.iter("fermata"))) == 1
```

## Armadilhas

- A apojatura no fim do compasso vem **depois** da nota na mesma voz; o instante dela no XML é o da barra, mas o
  compasso é o da nota.
- `:` no nome da barra não basta para saber o lado: só vale a parte antes do `-`.

## Critérios

| # | Comando (na raiz do projeto) | Resultado esperado | Hoje |
|---|---|---|---|
| 1 | `.venv/bin/python -m pytest -q testes/test_correcao_18.py` | `5 passed` | falha: 5 falham |
| 2 | `.venv/bin/python -m pytest -q` | `139 passed` | passa, com 134 testes |
| 3 | `.venv/bin/python docs/planos/correcoes/regua/conferir_regua.py 18` | a última linha é `REGUA DO PASSO 18: OK` | falha |
| 4 | `.venv/bin/python docs/planos/correcoes/regua/midi_igual.py`, depois do `scripts/converter-todos.py` | `MIDI igual nas 34 partituras` | passa |

## Efeito na régua

- `ligaduras`: de 2 para 0.
- Não pode piorar: todos os outros campos.
