# 17 - Prova final

## Objetivo

Provar que as correções valem para peças que ninguém olhou enquanto elas eram feitas, e que nada do que já
funcionava se perdeu. Sem isso, o zero da régua poderia ser só ajuste às 50 peças conhecidas.

## Antes de começar

- O passo 16 está pronto: `.venv/bin/python -m pytest -q` passa inteiro.
- `git diff --stat` não mostra nada.

## Arquivos

- `docs/plano.md` (alterar)
- `saida/_resumo.csv` (alterar): gerado por comando

## O que fazer

Este passo **não muda código do conversor**. Se a prova falhar, não tente consertar: responda BLOQUEADO com a
saída. Quem decide o que fazer é o arquiteto.

1. Converta de novo as 31 peças de desenvolvimento. O resumo do lote vai para o git; as contagens mudam (há
   mais ligaduras, dinâmicas e pausas), mas a comparação com o MIDI não pode mudar:

```bash
.venv/bin/python scripts/converter-todos.py -j 3
```

2. Atualize o plano do projeto com `.venv/bin/python docs/planos/correcoes/aplicar.py 17`, que aplica o
   bloco abaixo.
3. Rode os critérios.

### `docs/plano.md` (alterar)

```diff
--- a/docs/plano.md
+++ b/docs/plano.md
@@ -355,6 +355,16 @@
 sai de ponta-cabeça (`inverted`) se não se pedir `upright`; (5) ligadura de expressão que
 começa numa pauta e termina em outra não é desenhada (cada `Slur` fica numa `PartStaff`).
 
+### Fase 6: leitura igual à da partitura
+
+**Correções 01 a 17** (`docs/planos/correcoes/`): o MusicXML passa a dizer o que o LilyPond
+**imprimiu**, e não o que o music21 deduz. A captura (formato 3) descreve cada cabeça de nota (`cabeca`) e
+cada símbolo visível (`simbolo`) no fim da partitura; `conversor/impressao.py` e `conversor/direcoes.py`
+ajustam o XML pronto, achando cada nota pelo `id="nN"`. A régua
+(`docs/planos/correcoes/regua/medir.py`) conta os erros de leitura em 50 peças do Mutopia, e a prova final
+(`regua/prova_final.py`), em outras 50. Entraram também os itens 12 e 13 do passo 18 (feixes manuais e
+trêmulo).
+
 ## Riscos e decisões em aberto
 
 | Risco | Plano |
@@ -362,7 +372,7 @@
 | `convert-ly` falha em arquivos muito antigos (2.0–2.8) | Medir na Fase 0; se forem muitos, manter uma lista de correções manuais à parte, como os `musicxml_special/` do Hymn_Grabber |
 | Arquivos que mexem no comportamento de contextos (`\remove`, engravers próprios) | Os engravers da captura são acrescentados por último; avisar quando o arquivo remove `Timing_translator` etc. |
 | Vozes que mudam de pauta (`\change Staff`), comum em piano | O evento sai na voz de origem com a pauta do momento; no MusicXML vira `<staff>` por nota, o que o formato permite |
-| Feixes manuais `[ ]` contra os automáticos | Para "tocar/estudar", deixar o music21 calcular; os manuais entram na Fase 5 |
+| Feixes manuais `[ ]` contra os automáticos | Resolvido: saem como o LilyPond os imprimiu (Fase 6); só os que ligam as duas pautas ficam de fora |
 | Peças com muitos movimentos ou `\book` | Um MusicXML por `\score`, com o número no nome |
 | Versão do LilyPond | Fixada em 2.26.0 no `instalar-lilypond.sh`; registrar no `_resumo.csv` |
 
```

## Armadilhas

- A amostra final só roda aqui. Não a use para ajustar o código: depois de vista, ela deixa de provar algo.
- O `converter-todos.py` imprime tudo o que mudou no resumo. É esperado que quase toda linha mude
  (`segundos`, `hash` e as contagens de notação); o que importa é o critério 2.
- O `converter-todos.py` pode sair com status diferente de 0 por causa de avisos. Olhe o critério 2, não o
  status dele.

## Critérios

| # | Comando (na raiz do projeto) | Resultado esperado | Hoje |
|---|---|---|---|
| 1 | `.venv/bin/python docs/planos/correcoes/regua/prova_final.py` | a última linha é `PROVA FINAL: PASSOU`, status 0 | falha com o conversor antigo (antes do passo 01) |
| 2 | `.venv/bin/python docs/planos/correcoes/regua/midi_igual.py` | `MIDI igual nas 34 partituras`, status 0 | passa |
| 3 | `.venv/bin/python -m pytest -q` | `134 passed`, nenhum `failed` nem `skipped` | passa |
| 4 | `grep -c "Fase 6: leitura igual" docs/plano.md` | `1` | falha: `0` |
| 5 | `git diff --stat -- conversor ly testes` | não imprime nada | passa |
| 6 | `.venv/bin/python docs/planos/correcoes/regua/conferir_regua.py 16` | a última linha é `REGUA DO PASSO 16: OK` | passa |

## Efeito na régua

- Muda: nenhum campo. A régua de 50 peças tem de ficar **igual** à do passo 16, porque o código não mudou.
- Não pode piorar: nenhum campo.
