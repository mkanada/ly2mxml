# 14 - Quiálteras

## Objetivo

O número da quiáltera aparece onde a partitura o mostra e só ali, e as durações continuam certas.

## Antes de começar

- O passo 13 está pronto: `.venv/bin/python -m pytest -q testes/test_correcao_13.py` passa.
- `git diff --stat` não mostra nada: o passo anterior já teve o seu commit.

## Arquivos

- `conversor/impressao.py` (alterar)
- `conversor/montagem.py` (alterar)
- `testes/test_correcao_14.py` (criar)

## O que fazer

O leitor precisa de um `<tuplet>` em volta de **toda** nota com `<time-modification>`; sem ele, conta o
valor cheio da nota e o compasso estoura. Mas o número só deve aparecer quando o LilyPond o imprimiu
(linha `simbolo` de nome `TupletNumber`). Nos outros casos, o `<tuplet>` leva `show-number="none"` e
`bracket="no"`.

`montagem._grupos` diz a que quiáltera pertence cada nota. Três ajustes acompanham:

- o buraco de uma voz dentro da quiáltera (`\tuplet 3/2 { c8 s d }`) vira pausa escondida com a mesma
  razão, para fazer parte do grupo;
- `c4*2/3` passa a guardar a figura impressa (semínima) e vira quiáltera de número escondido;
- a chamada `makeTupletBrackets` do music21 sai.

O código exato está abaixo. Ele já foi testado nesta ordem, então não é preciso adaptar nada. Há um comando
que grava os arquivos novos e aplica os blocos `diff` deste documento:

```bash
.venv/bin/python docs/planos/correcoes/aplicar.py 14
```

Também pode ser feito à mão, com `Write` e `Edit`; o resultado tem de ser o mesmo. Depois leia o
`git diff` e confira que ele faz o que está descrito acima.

### `conversor/impressao.py` (alterar)

```diff
diff --git a/conversor/impressao.py b/conversor/impressao.py
index c259dca..bdae64f 100644
--- a/conversor/impressao.py
+++ b/conversor/impressao.py
@@ -142,6 +142,66 @@ def tremolos(raiz, ps):
                 el.append(t)
 
 
+def quialteras(raiz, ps, grupos):
+    """Um `<tuplet>` por quiáltera e por compasso; o número só aparece onde o LilyPond o imprimiu.
+
+    `grupos`: ver `montagem._grupos`. Toda nota de quiáltera fica dentro de um grupo, mesmo com o
+    número escondido: sem o `<tuplet>`, o leitor conta o valor cheio dela.
+    """
+    visiveis = {(s.voz, s.t): s.numero for s in ps.simbolos if s.nome == "TupletNumber"}
+    prontos = []
+
+    def marcar(grupo, chave):
+        prontos.append((grupo, chave))
+
+    def escrever(grupo, numero):
+        mostra = numero is not None
+        for nota, tipo in ((grupo[0], "start"), (grupo[-1], "stop")):
+            atributos = {"number": "1", "type": tipo}
+            if tipo == "start" and not mostra:
+                atributos.update({"bracket": "no", "show-number": "none"})
+            el = _notacoes(nota)
+            tuplet = el.makeelement("tuplet", atributos)
+            el.insert(0 if tipo == "start" else len(el), tuplet)
+            if tipo == "start" and mostra and nota.findtext("time-modification/actual-notes") != str(numero):
+                # Quiáltera dentro de quiáltera: a razão da nota é a das duas juntas.
+                atual = tuplet.makeelement("tuplet-actual", {})
+                n = atual.makeelement("tuplet-number", {})
+                n.text = str(numero)
+                atual.append(n)
+                tuplet.append(atual)
+
+    for compasso in raiz.iter("measure"):
+        por_voz = {}
+        for nota in compasso.iter("note"):
+            for el in nota.findall("notations"):
+                _tirar(el, "tuplet")
+                if len(el) == 0:
+                    nota.remove(el)
+            if nota.find("chord") is None and nota.find("grace") is None:
+                por_voz.setdefault(nota.findtext("voice"), []).append(nota)
+        for notas in por_voz.values():
+            grupo, atual = [], None
+            for nota in notas + [None]:
+                chave = None
+                tm = nota.find("time-modification") if nota is not None else None
+                if tm is not None and nota.find("notations/ornaments/tremolo[@type!='single']") is None:
+                    chave = grupos.get(nota.get("id")) or (tm.findtext("actual-notes"), tm.findtext("normal-notes"))
+                if chave != atual and grupo:
+                    marcar(grupo, atual)
+                    grupo = []
+                atual = chave
+                if chave is not None:
+                    grupo.append(nota)
+    # Uma quiáltera que passa de uma pauta para a outra vira dois grupos: o número sai só no maior.
+    maior = {}
+    for k, (grupo, chave) in enumerate(prontos):
+        if len(chave) == 5 and chave[:2] in visiveis and len(grupo) > len(prontos[maior[chave]][0] if chave in maior else ()):
+            maior[chave] = k
+    for k, (grupo, chave) in enumerate(prontos):
+        escrever(grupo, visiveis[chave[:2]] if maior.get(chave) == k else None)
+
+
 def dedilhado(raiz, ps, soltos):
     """Cada dedo na nota dele. `soltos`: dedos escritos no acorde inteiro (`<c e>-4-2`), pelo número
     da primeira nota; vão para a primeira nota do acorde."""
```

### `conversor/montagem.py` (alterar)

```diff
diff --git a/conversor/montagem.py b/conversor/montagem.py
index 990829b..4b8285c 100644
--- a/conversor/montagem.py
+++ b/conversor/montagem.py
@@ -66,6 +66,7 @@ class Montagem:
     pauta_xml: dict = field(default_factory=dict)    # pauta da captura -> número do <staff>
     dedos_de: dict = field(default_factory=dict)     # nº da 1ª nota do acorde -> dedilhado solto
     quintas: dict = field(default_factory=dict)      # pauta (1, 2...) -> {índice do compasso: fifths}
+    escondidas: dict = field(default_factory=dict)   # id da pausa escondida -> quiáltera dela
     _avisados: set = field(default_factory=set)
 
     def avisar(self, texto):
@@ -655,11 +656,11 @@ def _preencher_voz(m, voz, md, pedacos, quialteras):
                      f"descartada")
             continue
         if p.ini > cursor:
-            _inserir_pausa_escondida(voz, md, cursor, p.ini)
+            _esconder_buraco(m, voz, md, cursor, p.ini, p.acorde.voz, quialteras)
         _inserir_peca(m, voz, md, p, quialteras)
         cursor = p.fim
     if cursor < md.t1 and pedacos:
-        _inserir_pausa_escondida(voz, md, cursor, md.t1)
+        _esconder_buraco(m, voz, md, cursor, md.t1, pedacos[-1].acorde.voz, quialteras)
     elif not pedacos:
         r = note.Rest()
         r.duration = duration.Duration((md.t1 - md.t0) * QUATRO)
@@ -668,10 +669,30 @@ def _preencher_voz(m, voz, md, pedacos, quialteras):
         voz.insert(0, r)
 
 
-def _inserir_pausa_escondida(voz, md, ini, fim):
+def _esconder_buraco(m, voz, md, ini, fim, n_voz, quialteras):
+    """Pausas escondidas de `ini` a `fim`, partidas onde começa ou termina uma quiáltera da voz (um
+    `s16` dentro dela faz parte do grupo)."""
+    quialteras = [(n_voz, *q) for q in quialteras.get(n_voz, ())]
+    cortes = sorted({ini, fim} | {t for q in quialteras for t in q[1:3] if ini < t < fim})
+    for a, b in zip(cortes, cortes[1:]):
+        dentro = [q for q in quialteras if q[1] <= a and b <= q[2]]
+        _inserir_pausa_escondida(m, voz, md, a, b, max(dentro, key=lambda q: q[1], default=None))
+
+
+def _inserir_pausa_escondida(m, voz, md, ini, fim, quialtera=None):
     off = (ini - md.t0) * QUATRO
-    for d in _duracoes((fim - ini) * QUATRO):
+    num, den = quialtera[3:] if quialtera else (1, 1)
+    durs = _duracoes((fim - ini) * QUATRO * Fraction(num, den))
+    if any(d.tuplets for d in durs):            # não cabe na quiáltera com figuras simples
+        quialtera, durs = None, _duracoes((fim - ini) * QUATRO)
+    for d in durs:
         r = note.Rest()
+        if quialtera:
+            d.appendTuplet(duration.Tuplet(numberNotesActual=num, numberNotesNormal=den,
+                                           durationActual=duration.Duration(type=d.type),
+                                           durationNormal=duration.Duration(type=d.type)))
+            r.id = f"e{len(m.escondidas)}"
+            m.escondidas[r.id] = quialtera
         r.duration = d
         r.style.hideObjectOnPrint = True
         voz.insert(off, r)
@@ -706,11 +727,11 @@ def _durs_da_peca(p, ql, quialtera):
     """Durações do pedaço: a figura exata quando o pedaço é o acorde inteiro.
 
     `quialtera` é o `(início, fim, num, den)` da quiáltera que contém o acorde, ou None. Sem ela,
-    uma escala (`c4*2/3`) não vira quiáltera: o music21 escolhe a figura.
+    uma escala (`c4*2/3`) também vira quiáltera, mas com o número escondido (ver
+    `impressao.quialteras`): só assim a figura impressa e a duração ficam as duas certas.
     """
     a = p.acorde
-    if p.primeiro and p.ultimo and not a.compasso_inteiro and (a.figura.escala == 1
-                                                               or quialtera is not None):
+    if p.primeiro and p.ultimo and not a.compasso_inteiro:
         d = _duracao_figura(a.figura, quialtera[2:] if quialtera else None)
         if d is not None and d.quarterLength == ql:
             return [d]
@@ -805,10 +826,6 @@ def _intervalos_quialtera(ps):
 # ---------------------------------------------------------------------------
 
 def _gravar(m, sc, saida: Path):
-    for parte in sc.parts:
-        for md in parte.getElementsByClass(stream.Measure):
-            for v in md.voices:
-                stream.makeNotation.makeTupletBrackets(v, inPlace=True)
     antes = defaults.divisionsPerQuarter
     defaults.divisionsPerQuarter = _divisoes(m, antes)
     try:
@@ -828,6 +845,18 @@ def _divisoes(m, minimo):
     return d
 
 
+def _grupos(m):
+    """`{id do XML: (voz, início, fim, num, den)}`: a quiáltera mais interna de cada nota e pausa."""
+    intervalos, grupos = _intervalos_quialtera(m.ps), dict(m.escondidas)
+    for voz in m.ps.vozes.values():
+        for a in voz.acordes:
+            q = _quialtera_de(intervalos, a) if a.g == 0 else None
+            if q is not None:
+                for elem, _, _ in m.refs.get(id(a), []):
+                    grupos[(elem.notes[0] if hasattr(elem, "notes") else elem).id] = (a.voz, *q)
+    return grupos
+
+
 def _ids(m):
     """`{(t, g): [(voz, pauta, é nota, id do primeiro pedaço, id do último)]}` do que foi escrito."""
     ids = {}
@@ -874,6 +903,7 @@ def _pos_processar(m, saida: Path):
     impressao.hastes(raiz, m.ps)
     impressao.feixes(raiz, m.ps)
     impressao.tremolos(raiz, m.ps)
+    impressao.quialteras(raiz, m.ps, _grupos(m))
     impressao.armaduras(raiz, m.ps, m.n_pautas, m.quintas)
     impressao.dedilhado(raiz, m.ps, m.dedos_de)
     direcoes.aplicar(raiz, m.ps, m.medidas, m.pauta_xml)
```

### `testes/test_correcao_14.py` (criar)

```python
"""Correção 14: quiálteras."""
import pytest

from conftest import piano, xml_de


def quialteras(raiz):
    return [(t.get("type"), t.get("show-number")) for t in raiz.iter("tuplet")]


@pytest.mark.lilypond
def test_uma_por_grupo(tmp_path):
    raiz = xml_de(piano("\\tuplet 3/2 { c'8 d' e' } \\tuplet 3/2 { c' d' e' } c'2", "c1"), tmp_path)
    assert quialteras(raiz) == [("start", None), ("stop", None)] * 2


@pytest.mark.lilypond
def test_numero_escondido(tmp_path):
    raiz = xml_de(piano("\\tuplet 3/2 { c'8 d' e' } \\omit TupletNumber \\tuplet 3/2 { c' d' e' } c'2", "c1"),
                  tmp_path)
    assert quialteras(raiz) == [("start", None), ("stop", None), ("start", "none"), ("stop", None)]


@pytest.mark.lilypond
def test_pausa_invisivel_dentro_da_quialtera(tmp_path):
    raiz = xml_de(piano("c'1", "<< { \\tuplet 3/2 { c8 s d } e4 f2 } \\\\ { c,1 } >>"), tmp_path)
    assert quialteras(raiz) == [("start", None), ("stop", None)]
    divisoes = int(raiz.findtext(".//divisions"))
    assert [int(n.findtext("duration")) * 3 for n in raiz.iter("note")
            if n.find("time-modification") is not None] == [divisoes] * 3


@pytest.mark.lilypond
def test_duracao_com_escala_guarda_a_figura(tmp_path):
    raiz = xml_de(piano("c'4*2/3 d'4*2/3 e'4*2/3 c'2", "c1"), tmp_path)
    notas = [n for n in raiz.iter("note") if n.findtext("staff") == "1"]
    assert [n.findtext("type") for n in notas] == ["quarter"] * 3 + ["half"]
    assert all(t.get("show-number") == "none" for t in raiz.iter("tuplet") if t.get("type") == "start")


@pytest.mark.lilypond
def test_quialtera_entre_as_pautas(tmp_path):
    raiz = xml_de("\\score { \\new PianoStaff << \\new Staff = \"a\" { \\tuplet 3/2 { c'8 d' "
                  "\\change Staff = \"b\" c } \\change Staff = \"a\" c'4 c'2 } "
                  "\\new Staff = \"b\" { \\clef bass c,1 } >> \\layout { } }\n", tmp_path)
    assert sum(t == "start" and n is None for t, n in quialteras(raiz)) == 1
    notas = [n.findtext("pitch/step") for n in raiz.iter("note") if n.find("time-modification") is not None]
    assert [n for n in notas if n] == ["C", "D", "C"]
```

## Armadilhas

- Se o buraco não cabe na quiáltera com figuras simples, a pausa escondida volta a ser comum (o `if any(d.tuplets ...)`). Sem isso, duas peças da régua ficam com o compasso errado.
- Uma quiáltera que muda de pauta vira dois grupos no XML. O número sai só no maior; nos dois, pareceria que há duas quiálteras.
- Nota de trêmulo também tem `<time-modification>`, mas não é quiáltera.

## Critérios

| # | Comando (na raiz do projeto) | Resultado esperado | Hoje |
|---|---|---|---|
| 1 | `.venv/bin/python -m pytest -q testes/test_correcao_14.py` | `5 passed`, nenhum `failed` nem `skipped` | falha: o arquivo de teste ainda não existe; com ele e sem a correção, 3 falham, 2 passam |
| 2 | `.venv/bin/python -m pytest -q` | `128 passed`, nenhum `failed` nem `skipped` | passa, com 123 testes |
| 3 | `.venv/bin/python docs/planos/correcoes/regua/conferir_regua.py 14` | a última linha é `REGUA DO PASSO 14: OK` | falha: `valores=18`, `quialteras=1764` |

O critério 3 converte as 50 peças e demora cerca de 2 minutos.

## Efeito na régua

| Campo | Antes deste passo | Depois |
|---|---|---|
| `valores` | 18 | 1 |
| `quialteras` | 1764 | 0 |
| `avisos` | 2 | 4 |

- Sobe, e é o esperado: `avisos`. Duas pausas de compasso da peça 42 caem dentro de uma quiáltera e o leitor reclama. O passo 15 resolve.
- Não pode piorar: todos os outros campos ficam **iguais** aos do passo anterior. A medida é determinística;
  qualquer diferença é desvio.

<details><summary>Régua completa esperada depois deste passo</summary>

```
sem_saida=0
notas=1
valores=1
pausas=42
formulas=3
quialteras=0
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
avisos=4
feixes=279
```

</details>
