# 13 - Pedal e linha de oitava

## Objetivo

`Ped.` e `*` aparecem onde foram escritos, e a linha de 8va cobre exatamente as notas que cobria na partitura.

## Antes de começar

- O passo 12 está pronto: `.venv/bin/python -m pytest -q testes/test_correcao_12.py` passa.
- `git diff --stat` não mostra nada: o passo anterior já teve o seu commit.

## Arquivos

- `conversor/direcoes.py` (alterar)
- `conversor/montagem.py` (alterar)
- `conversor/notacao.py` (alterar)
- `testes/test_correcao_13.py` (criar)

## O que fazer

Pedal: o leitor casa `start` com `stop` pela **ordem em que aparecem no arquivo**, e não pelo instante.
Por isso todos os pedais de um compasso vão para o fim dele, em ordem de tempo (`em_ordem=True`), cada um
com o seu `<backup>`/`<forward>`.

Oitava: o `stop` tem de vir logo depois da última nota debaixo da linha. Se a linha parar uma nota antes
ou depois, uma nota inteira é lida uma oitava fora.

Com isso saem de `notacao.py` as últimas funções antigas (`_pedais`, `_ottavas` e os ajudantes), e
`notacao.aplicar` passa a receber só `(m, acordes)`.

O código exato está abaixo. Ele já foi testado nesta ordem, então não é preciso adaptar nada. Há um comando
que grava os arquivos novos e aplica os blocos `diff` deste documento:

```bash
.venv/bin/python docs/planos/correcoes/aplicar.py 13
```

Também pode ser feito à mão, com `Write` e `Edit`; o resultado tem de ser o mesmo. Depois leia o
`git diff` e confira que ele faz o que está descrito acima.

### `conversor/direcoes.py` (alterar)

```diff
diff --git a/conversor/direcoes.py b/conversor/direcoes.py
index 7f4070d..69e5a8a 100644
--- a/conversor/direcoes.py
+++ b/conversor/direcoes.py
@@ -60,14 +60,15 @@ class Lugar:
                 if e.find("grace") is None:
                     cursor += Fraction(int(e.findtext("duration")), self.divisoes)
 
-    def inserir(self, t, pauta, direcao, fim=False):
+    def inserir(self, t, pauta, direcao, fim=False, em_ordem=False):
         """Põe a `<direction>` antes da primeira nota da pauta em `t`; sem nota ali, no fim do
-        compasso, com `<backup>`."""
+        compasso, com `<backup>`. Com `em_ordem`, sempre no fim do compasso: o leitor casa o começo
+        e o fim do pedal pela ordem em que aparecem no arquivo, e não pelo instante."""
         i = self.indice(t, fim)
         compasso = self.compassos[i]
         _el(direcao, "staff", str(pauta))
         for instante, nota in self.notas(i):
-            if instante == t and nota.findtext("staff", "1") == str(pauta):
+            if instante == t and nota.findtext("staff", "1") == str(pauta) and not em_ordem:
                 compasso.insert(list(compasso).index(nota), direcao)
                 return
         # Sem nota em `t`: no fim do compasso, com o cursor levado até `t` e trazido de volta. Não dá
@@ -125,12 +126,17 @@ def aplicar(raiz, ps, medidas, pauta_xml):
         return
     lugar = Lugar(raiz, medidas)
     abertos = {}                        # número do wedge -> instante em que termina
-    for s in sorted(ps.simbolos, key=lambda s: s.t):
+    # No mesmo instante, o `*` do pedal vem antes do `Ped.`.
+    for s in sorted(ps.simbolos, key=lambda s: (s.t, s.nome == "SustainPedal" and "*" not in s.texto)):
         if s.pauta and s.pauta not in pauta_xml:
             continue
         pauta = pauta_xml.get(s.pauta, 1)
         if s.nome == "Hairpin":
             _grampo(lugar, s, pauta, abertos, ps.fim)
+        elif s.nome in ("SustainPedal", "PianoPedalBracket"):
+            _pedal(lugar, s, pauta)
+        elif s.nome == "OttavaBracket":
+            _oitava(lugar, s, pauta)
         elif s.nome == "TrillSpanner":
             _trinado(lugar, s, pauta)
         elif s.nome in ("SegnoMark", "CodaMark"):
@@ -200,6 +206,41 @@ def _alvos(lugar, s, pauta):
     return [n for n in achadas if n is not None]
 
 
+def _pedal(lugar, s, pauta):
+    """`Ped.` e `*`, ou as duas pontas do colchete."""
+    if s.nome == "PianoPedalBracket":
+        pontas = [(s.t, "start"), (s.fim, "stop")]
+    else:
+        pontas = [(s.t, tipo) for marca, tipo in (("*", "stop"), ("Ped", "start")) if marca in s.texto]
+    colchete = "yes" if s.nome == "PianoPedalBracket" else "no"
+    for t, tipo in pontas:
+        if t is not None:
+            d = _direcao(lugar, "below")
+            _el(_el(d, "direction-type"), "pedal", type=tipo, line=colchete,
+                sign="no" if colchete == "yes" else "yes")
+            lugar.inserir(t, pauta, d, fim=t >= lugar.medidas[-1].t1, em_ordem=True)
+
+
+def _oitava(lugar, s, pauta):
+    """`\\ottava`: começa antes da primeira nota e termina depois da última debaixo da linha."""
+    ultima = lugar.nota_em(s.fim, pauta, parada=True) if s.fim is not None else None
+    if ultima is None:
+        return
+    tamanho = str(7 * abs(s.numero or 1) + 1)
+    d = _direcao(lugar, "above" if s.numero >= 0 else "below")
+    _el(_el(d, "direction-type"), "octave-shift", type="down" if s.numero >= 0 else "up", size=tamanho,
+        number=str(pauta))
+    lugar.inserir(s.t, pauta, d)
+    d = _direcao(lugar, "above" if s.numero >= 0 else "below")
+    _el(_el(d, "direction-type"), "octave-shift", type="stop", size=tamanho, number=str(pauta))
+    _el(d, "staff", str(pauta))
+    compasso = next(c for c in lugar.compassos if any(e is ultima for e in c))
+    k = next(i for i, e in enumerate(compasso) if e is ultima) + 1
+    while k < len(compasso) and compasso[k].tag == "note" and compasso[k].find("chord") is not None:
+        k += 1
+    compasso.insert(k, d)
+
+
 def _grampo(lugar, s, pauta, abertos, fim_da_peca):
     fim = s.fim if s.fim is not None else fim_da_peca
     if fim <= s.t:
```

### `conversor/montagem.py` (alterar)

```diff
diff --git a/conversor/montagem.py b/conversor/montagem.py
index d223f09..990829b 100644
--- a/conversor/montagem.py
+++ b/conversor/montagem.py
@@ -486,7 +486,7 @@ def _montar_pauta(m, ps, parte, n_pauta, base_voz, acordes, numeros, camadas, me
             _preencher_voz(m, v, md, [], qi)
             obj.insert(0, v)
         parte.insert(md.t0 * QUATRO, obj)
-    notacao.aplicar(m, ps, parte, n_pauta, acordes)
+    notacao.aplicar(m, acordes)
 
 
 def _estilo_da_formula(ps, n_pauta, t):
```

### `conversor/notacao.py` (alterar)

```diff
diff --git a/conversor/notacao.py b/conversor/notacao.py
index ec37d0f..6855612 100644
--- a/conversor/notacao.py
+++ b/conversor/notacao.py
@@ -1,15 +1,11 @@
-"""Notação que não muda as notas tocadas (passo 18): articulações, ornamentos, dinâmica,
-ligaduras de expressão, pedal, andamento, `\\ottava`, dedilhado, textos e metadados.
+"""Notação que não muda as notas tocadas (passo 18): articulações, ornamentos e metadados. O que
+não se prende a uma nota (dinâmica, texto, pedal...) fica em `direcoes`.
 
 Chamado por `montagem._montar_pauta` depois que as notas de uma pauta estão nos compassos. As
 notas criadas ficam em `Montagem.refs`: `id(acorde)` → lista de `(elemento, compasso, offset)`,
 um por pedaço do acorde (um acorde que atravessa a barra tem mais de um).
 """
-from fractions import Fraction
-
-from music21 import articulations, expressions, metadata, spanner
-
-QUATRO = Fraction(4)
+from music21 import articulations, expressions, metadata
 
 # Articulações do LilyPond (`articulation-type`) → classes do music21.
 ARTICULACOES = {
@@ -50,31 +46,14 @@ DINAMICAS = {"pppppp", "ppppp", "pppp", "ppp", "pp", "p", "mp", "mf", "f", "ff",
              "fffff", "ffffff", "fp", "sf", "sfp", "sfpp", "sfz", "sffz", "rfz", "rf", "fz", "sp",
              "spp", "pf", "n"}
 
-OTTAVAS = {1: "8va", -1: "8vb", 2: "15ma", -2: "15mb"}
-
-
-def aplicar(m, ps, parte, n_pauta, acordes):
-    """Aplica a notação desta pauta."""
-    por_voz = {}
-    for a in acordes:
-        if a.alturas:
-            por_voz.setdefault(a.voz, []).append(a)
-    for lista in por_voz.values():
-        lista.sort(key=lambda a: (a.t, a.g))
-
-    _decoracoes(m, acordes)
-    _pedais(m, ps, parte, n_pauta, por_voz)
-    _ottavas(m, ps, parte, n_pauta, acordes)
-
 
 # ---------------------------------------------------------------------------
 # Em cada acorde: articulações e ornamentos
 # ---------------------------------------------------------------------------
 
-def _decoracoes(m, acordes):
+def aplicar(m, acordes):
+    """Põe as articulações e os ornamentos de cada acorde na primeira nota escrita dele."""
     for a in acordes:
-        if not a.art:
-            continue
         refs = m.refs.get(id(a))
         if not refs:
             continue
@@ -94,68 +73,6 @@ def _decoracoes(m, acordes):
                 m.avisar_uma_vez(f"articulação {nome} ignorada")
 
 
-# ---------------------------------------------------------------------------
-# Marcas com início e fim
-# ---------------------------------------------------------------------------
-
-def _acorde_em(por_voz, voz, t, g):
-    """O acorde de notas da voz em `(t, g)` ou, na falta, o primeiro depois."""
-    return next((a for a in por_voz.get(voz, []) if (a.t, a.g) >= (t, g)), None)
-
-
-def _marcas(ps, n_pauta, tipos):
-    return [x for x in ps.marcas if x.tipo in tipos and x.pauta == n_pauta]
-
-
-def _pares(marcas, chave=lambda x: x.voz):
-    """Emparelha início e fim, por chave (a voz, em geral), na ordem do tempo."""
-    abertas, pares = {}, []
-    for x in sorted(marcas, key=lambda x: (x.t, x.g)):
-        k = chave(x)
-        if x.dados["dir"] == "inicio":
-            abertas.setdefault(k, []).append(x)
-        elif abertas.get(k):
-            pares.append((abertas[k].pop(), x))
-    return pares
-
-
-def _pedais(m, ps, parte, n_pauta, por_voz):
-    tipos = {"sustain": "sustain", "sostenuto": "sostenuto", "unacorda": "una-corda"}
-    marcas = _marcas(ps, n_pauta, {"pedal"})
-    for nome, tipo in tipos.items():
-        for ini, fim in _pares([x for x in marcas if x.dados["nome"] == nome]):
-            a = _acorde_em(por_voz, ini.voz, ini.t, ini.g)
-            b = _acorde_em(por_voz, fim.voz, fim.t, fim.g)
-            if a is None or b is None or not m.refs.get(id(a)) or not m.refs.get(id(b)):
-                continue
-            ini_elem, fim_elem = m.refs[id(a)][0][0], m.refs[id(b)][0][0]
-            if ini_elem is fim_elem:
-                continue
-            marca = expressions.PedalMark(ini_elem, fim_elem)
-            marca.pedalType = expressions.PedalType.Sustain if tipo == "sustain" else (
-                expressions.PedalType.Sostenuto if tipo == "sostenuto"
-                else expressions.PedalType.Soft)
-            marca.pedalForm = expressions.PedalForm.Line
-            parte.insert(0, marca)
-
-
-def _ottavas(m, ps, parte, n_pauta, acordes):
-    eventos = sorted(ps.ottavas.get(n_pauta, []))
-    for i, (t, n) in enumerate(eventos):
-        if n == 0:
-            continue
-        fim = eventos[i + 1][0] if i + 1 < len(eventos) else ps.fim
-        tipo = OTTAVAS.get(n)
-        if tipo is None:
-            m.avisar_uma_vez(f"\\ottava #{n} fora da tabela: ignorada")
-            continue
-        notas = [a for a in acordes if a.alturas and a.g == 0 and t <= a.t < fim]
-        notas = [r for a in notas for r in m.refs.get(id(a), [])]
-        if len(notas) < 2:
-            continue
-        parte.insert(0, spanner.Ottava(notas[0][0], notas[-1][0], type=tipo, transposing=False))
-
-
 # ---------------------------------------------------------------------------
 # Metadados
 # ---------------------------------------------------------------------------
```

### `testes/test_correcao_13.py` (criar)

```python
"""Correção 13: pedal e linha de oitava."""
import pytest

from conftest import piano, xml_de


def pedais(raiz):
    return [(p.get("type"), p.get("line")) for p in raiz.iter("pedal")]


@pytest.mark.lilypond
def test_troca_de_pedal(tmp_path):
    raiz = xml_de(piano("c'1 | c'1", "c2\\sustainOn d\\sustainOff\\sustainOn | c1\\sustainOff"), tmp_path)
    assert pedais(raiz) == [("start", "no"), ("stop", "no"), ("start", "no"), ("stop", "no")]


@pytest.mark.lilypond
def test_pedal_em_colchete(tmp_path):
    raiz = xml_de(piano("c'1 | c'1", "\\set Staff.pedalSustainStyle = #'bracket "
                        "c1\\sustainOn | c1\\sustainOff"), tmp_path)
    assert pedais(raiz) == [("start", "yes"), ("stop", "yes")]


@pytest.mark.lilypond
def test_pedal_no_contexto_dynamics(tmp_path):
    raiz = xml_de(piano("c'1", "c1", "\\new Dynamics { s4\\sustainOn s2 s4\\sustainOff }"), tmp_path)
    assert pedais(raiz) == [("start", "no"), ("stop", "no")]


@pytest.mark.lilypond
def test_una_corda_vira_texto(tmp_path):
    raiz = xml_de(piano("c'2 d'", "c2\\unaCorda d\\treCorde"), tmp_path)
    assert [w.text for w in raiz.iter("words")] == ["una corda", "tre corde"]


@pytest.mark.lilypond
def test_oitava_termina_depois_da_ultima_nota(tmp_path):
    raiz = xml_de(piano("\\ottava #1 c'''4 d''' \\ottava #0 e''2", "\\ottava #-1 c,1"), tmp_path)
    filhos = [e.findtext("pitch/step") if e.tag == "note" else x.get("type")
              for e in raiz.find(".//measure") if e.tag == "note" or e.tag == "direction"
              for x in [e.find(".//octave-shift")]]
    assert filhos == ["down", "C", "D", "stop", "E", "up", "C", "stop"]
```

## Armadilhas

- Na troca de pedal (`\sustainOff\sustainOn` na mesma nota), o `*` sai antes do `Ped.`.
- `type="down"` em `<octave-shift>` é a 8va **acima** da pauta: as notas estão escritas uma oitava abaixo do que soam.
- Se a última nota debaixo da linha for um acorde, o `stop` vai depois da última `<note>` dele.

## Critérios

| # | Comando (na raiz do projeto) | Resultado esperado | Hoje |
|---|---|---|---|
| 1 | `.venv/bin/python -m pytest -q testes/test_correcao_13.py` | `5 passed`, nenhum `failed` nem `skipped` | falha: o arquivo de teste ainda não existe; com ele e sem a correção, 3 falham, 2 passam |
| 2 | `.venv/bin/python -m pytest -q` | `123 passed`, nenhum `failed` nem `skipped` | passa, com 118 testes |
| 3 | `.venv/bin/python docs/planos/correcoes/regua/conferir_regua.py 13` | a última linha é `REGUA DO PASSO 13: OK` | falha: `oitavas=26`, `pedais=1409` |

O critério 3 converte as 50 peças e demora cerca de 2 minutos.

## Efeito na régua

| Campo | Antes deste passo | Depois |
|---|---|---|
| `oitavas` | 26 | 0 |
| `pedais` | 1409 | 0 |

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
