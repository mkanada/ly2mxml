# 09 - Textos, andamentos, segno, coda e "D.C."

## Objetivo

Os textos e as marcas de andamento saem como impressos e no lugar certo; os escondidos não saem.

## Antes de começar

- O passo 08 está pronto: `.venv/bin/python -m pytest -q testes/test_correcao_08.py` passa.
- `git diff --stat` não mostra nada: o passo anterior já teve o seu commit.

## Arquivos

- `conversor/direcoes.py` (alterar)
- `conversor/montagem.py` (alterar)
- `conversor/notacao.py` (alterar)
- `testes/test_correcao_09.py` (criar)

## O que fazer

Continua o passo 08, com a mesma `Lugar`. Os símbolos de texto viram `<words>`, o andamento com metrônomo
vira `<metronome>`, e segno e coda viram os elementos próprios. Alguns arquivos escrevem o segno como um
desenho dentro do texto (`\musicglyph "scripts.segno"`); o texto capturado traz esse nome, e ele tem de
virar símbolo, não aparecer por extenso.

A função antiga `_andamentos` e os `TextExpression` de `notacao.py` saem.

O código exato está abaixo. Ele já foi testado nesta ordem, então não é preciso adaptar nada. Há um comando
que grava os arquivos novos e aplica os blocos `diff` deste documento:

```bash
.venv/bin/python docs/planos/correcoes/aplicar.py 9
```

Também pode ser feito à mão, com `Write` e `Edit`; o resultado tem de ser o mesmo. Depois leia o
`git diff` e confira que ele faz o que está descrito acima.

### `conversor/direcoes.py` (alterar)

```diff
diff --git a/conversor/direcoes.py b/conversor/direcoes.py
index 55bfa57..bb6c0ff 100644
--- a/conversor/direcoes.py
+++ b/conversor/direcoes.py
@@ -1,4 +1,4 @@
-"""Dinâmicas e grampos, postos no MusicXML pronto.
+"""Dinâmicas, textos, andamentos e saltos, postos no MusicXML pronto.
 
 Cada símbolo impresso pelo LilyPond (linha `simbolo` da captura) vira uma `<direction>` no instante
 exato dele, mesmo quando não há nota ali (um `s4\\f` ou um contexto `\\new Dynamics`).
@@ -9,8 +9,12 @@ from fractions import Fraction
 
 from .notacao import DINAMICAS
 
+# Glifo escrito como texto (`\\markup { \\musicglyph "scripts.segno" }`): vira <direction>.
+MARCAS = {"scripts.segno": "segno", "scripts.coda": "coda"}
 GLIFO = re.compile(r"\b(?:scripts|accidentals|noteheads|rests|flags|clefs|dots|pedal|timesig)\.[\w.]+")
-TEXTOS = {"DynamicText", "DynamicTextSpanner"}
+TEXTOS = {"DynamicText", "DynamicTextSpanner", "TextScript", "MetronomeMark", "TextMark", "RehearsalMark",
+          "SectionLabel", "JumpScript", "SostenutoPedal", "UnaCordaPedal", "MultiMeasureRestText"}
+UNIDADES = {0: "whole", 1: "half", 2: "quarter", 3: "eighth", 4: "16th", 5: "32nd"}
 
 
 def _el(pai, tag, texto=None, **atributos):
@@ -80,6 +84,12 @@ class Lugar:
         _el(el, "duration", str(abs(passo)))
         return el
 
+    def ultima(self, t, pauta):
+        """O instante da última nota ou pausa da pauta no compasso que termina em `t`."""
+        i = self.indice(t, True)
+        return max((q for q, nota in self.notas(i) if nota.findtext("staff", "1") == str(pauta)),
+                   default=self.inicios[i])
+
 
 def _direcao(lugar, lado):
     return lugar.parte.makeelement("direction", {"placement": lado})
@@ -97,20 +107,44 @@ def aplicar(raiz, ps, medidas, pauta_xml):
         pauta = pauta_xml.get(s.pauta, 1)
         if s.nome == "Hairpin":
             _grampo(lugar, s, pauta, abertos, ps.fim)
+        elif s.nome in ("SegnoMark", "CodaMark"):
+            d = _direcao(lugar, "above")
+            _el(_el(d, "direction-type"), "segno" if s.nome == "SegnoMark" else "coda")
+            lugar.inserir(s.t, pauta, d)
         elif s.nome in TEXTOS:
             _texto(lugar, s, pauta)
 
 
 def _texto(lugar, s, pauta):
-    texto = " ".join(GLIFO.sub(" ", s.texto).split())
-    lado = {1: "above", -1: "below"}.get(s.lado, "below")
+    texto = s.texto
+    for glifo in GLIFO.findall(texto):
+        if glifo in MARCAS:
+            d = _direcao(lugar, "above")
+            _el(_el(d, "direction-type"), MARCAS[glifo])
+            no_fim = s.t >= lugar.medidas[-1].t1
+            lugar.inserir(lugar.ultima(s.t, pauta) if no_fim else s.t, pauta, d)
+    texto = " ".join(GLIFO.sub(" ", texto).split())
+    dinamica = s.nome in ("DynamicText", "DynamicTextSpanner")
+    embaixo = dinamica or s.nome in ("TextScript", "MultiMeasureRestText")
+    lado = {1: "above", -1: "below"}.get(s.lado, "below" if embaixo else "above")
     d = _direcao(lugar, lado)
     if s.nome == "DynamicText" and texto in DINAMICAS:
         _el(_el(_el(d, "direction-type"), "dynamics"), texto)
     elif texto:
-        _el(_el(d, "direction-type"), "words", texto, font_style="italic")
+        _el(_el(d, "direction-type"), "words", texto,
+            **({"font_style": "italic"} if dinamica else {}),
+            **({"font_weight": "bold"} if s.nome == "MetronomeMark" else {}))
+    if s.nome == "MetronomeMark" and s.bpm is not None and s.unidade:
+        m = _el(_el(d, "direction-type"), "metronome")
+        _el(m, "beat-unit", UNIDADES.get(s.unidade["fig"], "quarter"))
+        for _ in range(s.unidade["pontos"]):
+            _el(m, "beat-unit-dot")
+        _el(m, "per-minute", str(s.bpm[0] if isinstance(s.bpm, list) else s.bpm))
     if len(d):
-        lugar.inserir(s.t, pauta, d)
+        # "D.C. al Fine" fica na última nota do compasso que termina ali: no instante da barra, o
+        # leitor o desenharia depois dela.
+        no_fim = s.nome == "JumpScript" or s.t >= lugar.medidas[-1].t1
+        lugar.inserir(lugar.ultima(s.t, pauta) if no_fim else s.t, pauta, d)
 
 
 def _grampo(lugar, s, pauta, abertos, fim_da_peca):
```

### `conversor/montagem.py` (alterar)

```diff
diff --git a/conversor/montagem.py b/conversor/montagem.py
index 152434c..10798a4 100644
--- a/conversor/montagem.py
+++ b/conversor/montagem.py
@@ -60,7 +60,6 @@ class Montagem:
     ps: object
     avisos: list = field(default_factory=list)
     implicitos: list = field(default_factory=list)   # rótulos dos compassos que não contam
-    primeira_pauta: int = 0
     refs: dict = field(default_factory=dict)         # id(acorde) -> [(elemento, compasso, offset)]
     n_pautas: int = 1
     medidas: list = field(default_factory=list)
@@ -381,7 +380,6 @@ def _construir(m: Montagem):
         m.avisar(f"{perdidos} acordes em pautas ignoradas descartados")
 
     camadas = _camadas([a for lista in por_pauta.values() for a in lista])
-    m.primeira_pauta = ativas[0]
     m.n_pautas = len(ativas)
     m.medidas = medidas
     m.pauta_xml = {n: i for i, n in enumerate(ativas, 1)}
@@ -485,8 +483,7 @@ def _montar_pauta(m, ps, parte, n_pauta, base_voz, acordes, numeros, camadas, me
             _preencher_voz(m, v, md, [], qi)
             obj.insert(0, v)
         parte.insert(md.t0 * QUATRO, obj)
-    notacao.aplicar(m, ps, parte, n_pauta, acordes, {id(md): obj for md, obj in zip(medidas, por_medida)},
-                    medidas, compasso_de, n_pauta == m.primeira_pauta)
+    notacao.aplicar(m, ps, parte, n_pauta, acordes)
 
 
 def _estilo_da_formula(ps, n_pauta, t):
```

### `conversor/notacao.py` (alterar)

```diff
diff --git a/conversor/notacao.py b/conversor/notacao.py
index 2f8ab81..f6cd883 100644
--- a/conversor/notacao.py
+++ b/conversor/notacao.py
@@ -7,7 +7,7 @@ um por pedaço do acorde (um acorde que atravessa a barra tem mais de um).
 """
 from fractions import Fraction
 
-from music21 import (articulations, duration, expressions, metadata, spanner, tempo)
+from music21 import articulations, expressions, metadata, spanner
 
 QUATRO = Fraction(4)
 
@@ -53,8 +53,8 @@ DINAMICAS = {"pppppp", "ppppp", "pppp", "ppp", "pp", "p", "mp", "mf", "f", "ff",
 OTTAVAS = {1: "8va", -1: "8vb", 2: "15ma", -2: "15mb"}
 
 
-def aplicar(m, ps, parte, n_pauta, acordes, obj_de, medidas, compasso_de, primeira):
-    """Aplica a notação desta pauta. `obj_de`: `id(compasso)` → `Measure` desta pauta."""
+def aplicar(m, ps, parte, n_pauta, acordes):
+    """Aplica a notação desta pauta."""
     por_voz = {}
     for a in acordes:
         if a.alturas:
@@ -62,26 +62,24 @@ def aplicar(m, ps, parte, n_pauta, acordes, obj_de, medidas, compasso_de, primei
     for lista in por_voz.values():
         lista.sort(key=lambda a: (a.t, a.g))
 
-    _decoracoes(m, acordes, obj_de)
+    _decoracoes(m, acordes)
     _expressoes(m, ps, parte, n_pauta, por_voz)
     _pedais(m, ps, parte, n_pauta, por_voz)
     _ottavas(m, ps, parte, n_pauta, acordes)
-    if primeira:
-        _andamentos(m, ps, obj_de, medidas, compasso_de)
 
 
 # ---------------------------------------------------------------------------
-# Em cada acorde: articulações, ornamentos, dedilhado e textos
+# Em cada acorde: articulações, ornamentos e dedilhado
 # ---------------------------------------------------------------------------
 
-def _decoracoes(m, acordes, obj_de):
+def _decoracoes(m, acordes):
     for a in acordes:
-        if not (a.art or a.dedo or a.textos):
+        if not (a.art or a.dedo):
             continue
         refs = m.refs.get(id(a))
         if not refs:
             continue
-        elem, md, off = refs[0]
+        elem = refs[0][0]
         for nome in a.art:
             if nome in ARTICULACOES:
                 elem.articulations.append(ARTICULACOES[nome]())
@@ -97,8 +95,6 @@ def _decoracoes(m, acordes, obj_de):
                 m.avisar_uma_vez(f"articulação {nome} ignorada")
         if a.dedo is not None:
             elem.articulations.append(articulations.Fingering(a.dedo))
-        for texto in a.textos:
-            obj_de[id(md)].insert(off, expressions.TextExpression(texto))
 
 
 # ---------------------------------------------------------------------------
@@ -179,31 +175,9 @@ def _ottavas(m, ps, parte, n_pauta, acordes):
 
 
 # ---------------------------------------------------------------------------
-# Andamento e metadados
+# Metadados
 # ---------------------------------------------------------------------------
 
-def _andamentos(m, ps, obj_de, medidas, compasso_de):
-    for x in ps.andamentos:
-        md = compasso_de(x["t"])
-        off = (x["t"] - md.t0) * QUATRO
-        bpm, unidade = x["bpm"], x["unidade"]
-        texto = x["texto"] or None
-        if isinstance(bpm, list):
-            bpm = bpm[0]
-        if bpm is None or bpm == "null":
-            marca = tempo.TempoText(texto) if texto else None
-        else:
-            referente = None
-            if unidade is not None:
-                from .montagem import TIPOS
-                tipo = TIPOS.get(unidade["fig"])
-                if tipo:
-                    referente = duration.Duration(type=tipo, dots=unidade["pontos"])
-            marca = tempo.MetronomeMark(text=texto, number=bpm, referent=referente)
-        if marca is not None:
-            obj_de[id(md)].insert(off, marca)
-
-
 def preencher_metadados(ps, md: metadata.Metadata):
     """Título, compositor e afins a partir do `\\header` (com os campos do Mutopia como
     reserva). A licença do Mutopia vai em `copyright`: o acervo pede atribuição."""
```

### `testes/test_correcao_09.py` (criar)

```python
"""Correção 09: textos, andamentos, segno, coda e "D.C."."""
import pytest

from conftest import piano, xml_de


def palavras(raiz):
    return [w.text for w in raiz.iter("words")]


@pytest.mark.lilypond
def test_texto_numa_pausa_invisivel(tmp_path):
    raiz = xml_de(piano("c'2 d'", "c1", "\\new Dynamics { s4 s4_\"dolce\" s2 }"), tmp_path)
    assert palavras(raiz) == ["dolce"]


@pytest.mark.lilypond
def test_andamento_com_metronomo(tmp_path):
    raiz = xml_de(piano("\\tempo \"Andante\" 4. = 66 \\time 6/8 c'2. | \\tempo \"Vivo\" c'2.", "c2. | c2."),
                  tmp_path)
    textos = palavras(raiz)
    assert textos[0].startswith("Andante") and textos[-1] == "Vivo"
    m, = raiz.iter("metronome")
    assert m.findtext("beat-unit") == "quarter" and m.find("beat-unit-dot") is not None
    assert m.findtext("per-minute") == "66"


@pytest.mark.lilypond
def test_andamento_so_para_o_midi_nao_aparece(tmp_path):
    raiz = xml_de(piano("\\set Score.tempoHideNote = ##t \\tempo 4 = 100 c'1", "c1"), tmp_path)
    assert not list(raiz.iter("metronome")) and not palavras(raiz)


@pytest.mark.lilypond
def test_segno_coda_e_da_capo(tmp_path):
    raiz = xml_de(piano("\\segnoMark 1 c'1 | \\codaMark 1 c'1 | c'2 d' \\jump \"D.C. al Fine\" | c'1",
                        "c1 | c1 | c1 | c1"), tmp_path)
    compassos = list(raiz.iter("measure"))
    assert compassos[0].find(".//segno") is not None and compassos[1].find(".//coda") is not None
    assert [w.text for w in compassos[2].iter("words")] == ["D.C. al Fine"]


@pytest.mark.lilypond
def test_glifo_dentro_do_texto(tmp_path):
    raiz = xml_de(piano("c'2 d'^\\markup { al \\musicglyph \"scripts.segno\" }", "c1"), tmp_path)
    assert palavras(raiz) == ["al"] and raiz.find(".//segno") is not None
```

## Armadilhas

- "D.C. al Fine" é impresso na barra final do compasso. Colocado nesse instante, o leitor o desenharia no compasso seguinte; por isso vai para a última nota do compasso que termina ali (`Lugar.ultima`).
- Nomes de glifo que não têm tradução (`noteheads.s2`, por exemplo) são apagados do texto, e o resto do texto fica.
- Andamento com `tempoHideNote` só muda o MIDI e não pode aparecer.

## Critérios

| # | Comando (na raiz do projeto) | Resultado esperado | Hoje |
|---|---|---|---|
| 1 | `.venv/bin/python -m pytest -q testes/test_correcao_09.py` | `5 passed`, nenhum `failed` nem `skipped` | falha: o arquivo de teste ainda não existe; com ele e sem a correção, 4 falham, 1 passa |
| 2 | `.venv/bin/python -m pytest -q` | `104 passed`, nenhum `failed` nem `skipped` | passa, com 99 testes |
| 3 | `.venv/bin/python docs/planos/correcoes/regua/conferir_regua.py 9` | a última linha é `REGUA DO PASSO 09: OK` | falha: `textos=425` |

O critério 3 converte as 50 peças e demora cerca de 2 minutos.

## Efeito na régua

| Campo | Antes deste passo | Depois |
|---|---|---|
| `sinais` | 106 | 104 |
| `textos` | 425 | 0 |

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
sinais=104
dedos=177
textos=0
avisos=9
feixes=279
```

</details>
