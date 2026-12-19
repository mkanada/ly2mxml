# Correções do conversor: zero erro de leitura

## Problema

Em 50 peças de piano do Mutopia, sorteadas, o MusicXML do `ly2mxml` foi comparado com a partitura que o
LilyPond imprime. O som está certo, porque o MIDI já era conferido. O que falta é a **leitura**: em
algumas peças longas um arredondamento tira do lugar tudo o que vem depois (é o número alto de `notas`), há
acidentes que o compositor não escreveu, armadura de uma mão na outra, vozes com as hastes
trocadas, quiálteras com número onde não há, ligaduras emaranhadas, dinâmicas e pedais perdidos. Seis das
50 nem convertem.

A causa comum: o conversor recebe do LilyPond os **eventos** da música e deixa o music21 adivinhar o
desenho. O LilyPond sabe como cada coisa foi impressa, e ninguém pergunta.

## Objetivo

Quem lê o MusicXML no aplicativo lê o mesmo que está na partitura do LilyPond: nas 50 peças da régua, zero
erro de leitura. Diferença só de aparência (espaço, posição exata, inclinação) é aceita.

## Fora do escopo

- Barra de colcheia que liga notas das duas pautas (campo `feixes`): o leitor não a desenha.
- Aparência: distância, tamanho, quebra de linha e de página.
- Converter o acervo inteiro do Mutopia. Só as 100 peças da régua podem ser convertidas.
- Corrigir erro que está no próprio arquivo `.ly`.

## Solução escolhida

1. A captura (`ly/captura.ly`) passa a ler, no fim da partitura, os **objetos gráficos** do LilyPond: como
   cada nota foi impressa (passo 02) e quais outros símbolos existem, onde começam e onde terminam
   (passo 07).
2. Cada `<note>` sai da montagem com um `id` igual ao número da nota na captura.
3. Funções pequenas e independentes mexem no XML **pronto**: `conversor/impressao.py`, no que pertence à
   nota, e `conversor/direcoes.py`, no que fica entre as notas. Cada passo acrescenta uma ou duas delas.

Alternativas descartadas: trocar o music21 por um gerador próprio (muito código para o mesmo resultado) e
ensinar ao music21 as regras do LilyPond (são muitas, e a partitura pode contrariá-las).

Tudo isto já foi feito e medido num protótipo, fora do projeto. Os passos são o protótipo fatiado: cada
trecho de código foi rodado na ordem em que aparece, e os números esperados são medidas, não estimativas.

## Régua

Comando, a partir da raiz do projeto:

```bash
.venv/bin/python docs/planos/correcoes/regua/medir.py
```

Cada campo conta **erros** nas 50 peças: símbolo que falta, que sobra ou que está no lugar errado.

| Campo | O que conta | Linha de base | Meta | Tolerância de piora |
|---|---|---|---|---|
| `sem_saida` | peças que não convertem | 6 | 0 | 0 |
| `notas` | nota que falta, sobra ou está em outro lugar | 8555 | 1 | 0 |
| `valores` | figura ou ponto diferente | 30 | 1 | 0 |
| `pausas` | pausa que falta, sobra ou mudou de figura | 446 | 0 | 0 |
| `formulas` | fórmula de compasso | 1 | 0 | 0 |
| `quialteras` | número de quiáltera que falta ou sobra | 1516 | 0 | 0 |
| `acidentes` | acidente que falta ou sobra | 2120 | 0 | 0 |
| `armaduras` | armadura | 8 | 0 | 0 |
| `claves` | clave | 68 | 1 | 0 |
| `oitavas` | linha de 8va | 136 | 0 | 0 |
| `hastes` | direção da haste | 41558 | 1 | 0 |
| `tremolos` | trêmulo | 162 | 0 | 0 |
| `dinamicas` | p, f, crescendo... | 614 | 0 | 0 |
| `pedais` | Ped. e * | 324 | 0 | 0 |
| `repeticoes` | barra de repetição, casa, segno | 4 | 2 | 0 |
| `ligaduras` | ligadura de expressão ou de frase | 690 | 0 | 0 |
| `sinais` | staccato, fermata, trinado... | 761 | 0 | 0 |
| `dedos` | dedilhado | 157 | 0 | 0 |
| `textos` | texto e andamento | 388 | 0 | 0 |
| `avisos` | avisos do leitor (Verovio) | 4 | 2 | 0 |
| `feixes` | grupo de barras de colcheia | 5222 | 279 | 0 |

Demora cerca de 2 minutos. O resultado é sempre o mesmo para o mesmo código. Cada passo traz, no fim, a
régua completa que se espera depois dele: é com ela que se compara, e não só com a meta. Alguns campos
**sobem** em certos passos, sempre previstos ali (no passo 01, por exemplo, seis peças começam a ser medidas).

O que sobra na meta é conhecido e aceito: um mi repetido no próprio arquivo da peça 14 (`notas`, `valores`
e `hastes`), uma clave escondida na peça 44, duas repetições (peças 04 e 18) que existem na música mas que
o LilyPond não desenha, porque outra barra as cobre, e os `feixes` entre pautas.

A régua está na versão 2, do passo 18, que é mais exigente. A linha de base e os números esperados dos passos
01 a 17 foram medidos com a versão 1 (na 2, `notas` começa em 8590).

`regua/conferir_regua.py NN` roda o mesmo comando e já compara com o esperado para o passo NN.

Se faltarem arquivos em `dados/mutopia/`, pare: são as 100 fontes da régua, fora do git, e só o arquiteto
as repõe.

## Autorizações

Os agentes podem, sem perguntar: editar os arquivos listados em cada passo; rodar os testes, a régua, o
`aplicar.py`, o `scripts/ly2json.sh` e o `scripts/converter-todos.py`; escrever em `saida/`; fazer um commit
local por passo.

Não podem: `git push`; rede; instalar ou atualizar programas; mexer em `dados/`, em
`docs/planos/correcoes/` (menos `estado.md`) ou em outro projeto; converter peças fora de `dados/`; apagar
arquivos; desfazer commits.

Commit por passo: **sim**, local, no branch atual, sem push. Só com os arquivos do passo e o `estado.md`:
nunca `git add -A`, porque há na raiz arquivos de configuração que não são do projeto. Mensagem:

```
Correção NN: título do passo

Co-Authored-By: Claude Haiku 5.5 <noreply@anthropic.com>
```

## Não pode mudar

- As notas: alturas, inícios e durações. Os testes contra o MIDI (`test_comparar_midi.py`) têm de passar em
  todos os passos.
- A linha de comando (`ly2mxml.py`) e os nomes das colunas de `saida/_resumo.csv`.
- Os testes que já existiam. Só podem mudar nos trechos que o próprio passo mostra.
- A régua inteira (`regua/`, conferida por `SHA256SUMS`).

## Passos

São sequenciais: cada um parte do código do anterior.

| # | Arquivo | O que faz | Depende de |
|---|---|---|---|
| 01 | [01-arquivos-antigos.md](01-arquivos-antigos.md) | Converter os arquivos antigos que hoje falham | nenhum |
| 02 | [02-captura-das-notas.md](02-captura-das-notas.md) | A captura diz como cada nota foi impressa | 01 |
| 03 | [03-acidentes.md](03-acidentes.md) | Só os acidentes impressos | 02 |
| 04 | [04-hastes-e-feixes.md](04-hastes-e-feixes.md) | Hastes e barras de colcheia | 03 |
| 05 | [05-armaduras.md](05-armaduras.md) | Armadura de cada pauta | 04 |
| 06 | [06-tremolos.md](06-tremolos.md) | Trêmulos | 05 |
| 07 | [07-captura-dos-simbolos.md](07-captura-dos-simbolos.md) | A captura diz quais outros símbolos foram impressos | 06 |
| 08 | [08-dinamicas-e-grampos.md](08-dinamicas-e-grampos.md) | Dinâmicas e grampos | 07 |
| 09 | [09-textos-e-andamentos.md](09-textos-e-andamentos.md) | Textos, andamentos, segno, coda e "D.C." | 08 |
| 10 | [10-sinais.md](10-sinais.md) | Articulações, ornamentos e fermatas | 09 |
| 11 | [11-dedilhado.md](11-dedilhado.md) | Dedilhado | 10 |
| 12 | [12-ligaduras.md](12-ligaduras.md) | Ligaduras de expressão e de frase | 11 |
| 13 | [13-pedais-e-oitavas.md](13-pedais-e-oitavas.md) | Pedal e linha de oitava | 12 |
| 14 | [14-quialteras.md](14-quialteras.md) | Quiálteras | 13 |
| 15 | [15-pausas-e-formulas.md](15-pausas-e-formulas.md) | Pausas e fórmulas de compasso | 14 |
| 16 | [16-repeticoes-e-vozes.md](16-repeticoes-e-vozes.md) | Repetição escrita à mão e ordem das vozes | 15 |
| 17 | [17-prova-final.md](17-prova-final.md) | Prova final com 50 peças que ninguém viu | 16 |
| 18 | [18-o-que-a-prova-achou.md](18-o-que-a-prova-achou.md) | Os quatro defeitos que a prova final achou | 17 |
