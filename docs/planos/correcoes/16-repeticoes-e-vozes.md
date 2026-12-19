# 16 - Repetição escrita à mão e ordem das vozes

## Objetivo

Barras de repetição desenhadas com `\bar ":|."` passam a valer como repetição, e a voz de cima é sempre a primeira.

## Antes de começar

- O passo 15 está pronto: `.venv/bin/python -m pytest -q testes/test_correcao_15.py` passa.
- `git diff --stat` não mostra nada: o passo anterior já teve o seu commit.

## Arquivos

- `conversor/montagem.py` (alterar)
- `testes/test_correcao_16.py` (criar)

## O que fazer

Muitos arquivos antigos desenham a repetição com `\bar`, sem `\repeat`. O LilyPond só imprime a barra, e o
MusicXML saía sem a repetição. O glifo diz tudo: se termina em `:`, a repetição começa ali; se começa com
`:`, termina ali.

O leitor põe as pausas da voz 1 em cima e as da voz 2 embaixo. Se a voz de haste para baixo sair como voz 1,
as pausas trocam de lugar. Por isso a montagem ordena as vozes de cada pauta pela direção das hastes.

O código exato está abaixo. Ele já foi testado nesta ordem, então não é preciso adaptar nada. Há um comando
que grava os arquivos novos e aplica os blocos `diff` deste documento:

```bash
.venv/bin/python docs/planos/correcoes/aplicar.py 16
```

Também pode ser feito à mão, com `Write` e `Edit`; o resultado tem de ser o mesmo. Depois leia o
`git diff` e confira que ele faz o que está descrito acima.

### `conversor/montagem.py` (alterar)

```diff
diff --git a/conversor/montagem.py b/conversor/montagem.py
index 72b210d..51e171d 100644
--- a/conversor/montagem.py
+++ b/conversor/montagem.py
@@ -104,7 +104,7 @@ def _compassos(m: Montagem):
     # repetição ou uma casa que começa ou termina no meio do compasso (`5.Inquietude`): o
     # MusicXML só tem repetição na barra, então o compasso é partido ali.
     barras = sorted({b.t for b in ps.barras if b.glifo not in ("", "|:", ":|:")})
-    cortes_rep = set()
+    cortes_rep = {b.t for b in ps.barras if ":" in b.glifo}      # `\bar ":|:"` escrito à mão
     for r in ps.repeticoes:
         if r.tipo in ("rep-inicio", "rep-fim", "volta") or (
                 r.tipo == "repeticao" and any(c[0] in ("start-repeat", "end-repeat", "volta")
@@ -284,6 +284,10 @@ def _atribuir_vozes(m: Montagem, pautas, por_pauta, camadas):
         for a in por_pauta[pauta]:
             if a.g != 0 and (a.voz, 0) not in por_voz:
                 so_gracas.add((a.voz, 0))
+        # Quem escreve para cima vem primeiro: o leitor põe as pausas da 1ª voz em cima.
+        def lado(v):
+            return -sum(m.ps.cabecas[h.n].haste for a in por_voz[v] for h in a.alturas[:1]
+                        if h.n in m.ps.cabecas)
         ordem = sorted(por_voz, key=lambda v: (-len(por_voz[v]), v))
         slots = []         # cada slot: intervalos disjuntos (união) ocupados
         mapa = {}
@@ -299,6 +303,10 @@ def _atribuir_vozes(m: Montagem, pautas, por_pauta, camadas):
                 destino = len(slots) - 1
             slots[destino] = _unir(slots[destino] + intervalos)
             mapa[v] = destino
+        if len(slots) > 1:
+            peso = [sum(lado(v) for v in mapa if mapa[v] == s) for s in range(len(slots))]
+            novo = {s: k for k, s in enumerate(sorted(range(len(slots)), key=lambda s: (peso[s], s)))}
+            mapa = {v: novo[s] for v, s in mapa.items()}
         for v in so_gracas:
             mapa[v] = 0
         if len(slots) > VOZES_POR_PAUTA:
@@ -543,6 +551,12 @@ def _repeticoes(m, ps, parte, por_medida, medidas, compasso_de):
                     if abertas[k][1] == list(r.dados["numeros"]):
                         casas.append((abertas.pop(k)[0], r.t, list(r.dados["numeros"])))
                         break
+    for b in ps.barras:
+        # Repetição desenhada à mão (`\bar ":|:"`), sem \repeat.
+        if b.glifo.startswith(":"):
+            fins.append(b.t)
+        if b.glifo.endswith(":") and b.t < ps.fim:
+            inicios.setdefault(b.t, 2)
     for ini, numeros, _ in abertas:
         casas.append((ini, ps.fim, numeros))
         m.avisar(f"casa {numeros} sem fim: vai até o fim da peça")
```

### `testes/test_correcao_16.py` (criar)

```python
"""Correção 16: repetição escrita à mão e ordem das vozes."""
import pytest

from conftest import piano, xml_de


@pytest.mark.lilypond
def test_repeticao_desenhada_com_bar(tmp_path):
    raiz = xml_de(piano("c'1 \\bar \".|:\" c'1 | d'1 \\bar \":|.\" e'1", "c1 c1 c1 c1"), tmp_path)
    repeticoes = [(i, r.get("direction")) for i, c in enumerate(raiz.iter("measure"), 1)
                  for r in c.iter("repeat")]
    assert repeticoes == [(2, "forward"), (3, "backward")]


@pytest.mark.lilypond
def test_voz_de_cima_vem_primeiro(tmp_path):
    raiz = xml_de(piano("<< \\new Voice { \\voiceTwo c'1*1/2 c'2 } \\new Voice { \\voiceOne e''4 r e'' r } >>",
                        "c1"), tmp_path)
    voz = {n.findtext("pitch/step"): n.findtext("voice") for n in raiz.iter("note")
           if n.findtext("staff") == "1" and n.find("pitch") is not None}
    assert voz == {"E": "1", "C": "2"}
```

## Armadilhas

- Uma barra `:..:` tanto termina quanto começa; os dois `if` são independentes.
- Barra de início no fim da peça é ignorada (`b.t < ps.fim`).
- Com uma voz só na pauta, a ordem não muda nada, e o código nem entra no `if`.

## Critérios

| # | Comando (na raiz do projeto) | Resultado esperado | Hoje |
|---|---|---|---|
| 1 | `.venv/bin/python -m pytest -q testes/test_correcao_16.py` | `2 passed`, nenhum `failed` nem `skipped` | falha: o arquivo de teste ainda não existe; com ele e sem a correção, 1 falha, 1 passa |
| 2 | `.venv/bin/python -m pytest -q` | `134 passed`, nenhum `failed` nem `skipped` | passa, com 132 testes |
| 3 | `.venv/bin/python docs/planos/correcoes/regua/conferir_regua.py 16` | a última linha é `REGUA DO PASSO 16: OK` | falha: `repeticoes=4` |

O critério 3 converte as 50 peças e demora cerca de 2 minutos.

## Efeito na régua

| Campo | Antes deste passo | Depois |
|---|---|---|
| `repeticoes` | 4 | 2 |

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
repeticoes=2
ligaduras=2
sinais=0
dedos=0
textos=0
avisos=2
feixes=279
```

</details>
