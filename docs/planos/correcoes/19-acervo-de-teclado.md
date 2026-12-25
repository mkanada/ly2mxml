# 19 - Peças de teclado que o acervo novo trouxe

## Objetivo

Converter as 44 peças de teclado do Mutopia que o filtro do app tinha deixado de fora (cravo, órgão, piano) e que
em parte não passavam. Medida: partituras que batem com o MIDI do próprio LilyPond.

## Resultado (642 peças, 820 partituras, 2026-12-24)

| | antes | depois |
|---|---|---|
| ok | 707 | 749 |
| midi-difere | 38 | 11 |
| ERRO-convert | 20 | 3 |
| piorou | | 0 |

- Régua (`amostra` e `amostra-final`): os mesmos números antes e depois.
- Sobra das peças novas: o livro de Royer (Mutopia 1723) e o livro principal de Couperin (907-1). Os dois usam
  biblioteca Scheme própria do LilyPond 2.11; os prelúdios e a alemanda de Couperin convertem um a um.

## O que estava errado

1. **Apojatura tomava a nota de outra voz** (`comparacao.py`). O pareamento pegava a primeira nota do MIDI da
   mesma altura na janela, mesmo sendo o começo de uma nota principal. Era o defeito mais comum dos `midi-difere`.
2. **`Timing_translator` fora do `Score`** (`captura.ly`): a captura via um compasso só. Agora o tempo vem de uma
   `Staff` que conta, de preferência a de fórmula que dê a duração do compasso.
3. **MIDI do LilyPond volta no tempo** ("Going back in MIDI time"): apojatura de uma voz sobre notas curtas de
   outra atrasa o resto do MIDI. Só nesse caso, e só se a comparação normal reprovar, as notas principais são
   conferidas contra um segundo MIDI sem apojaturas; o aviso "apojaturas não conferidas" fica na peça.
4. **Ligadura perdida** (`montagem.py`): ao dividir um acorde de figuras diferentes, o destino da ligadura caía
   em outra voz do MusicXML.
5. **Pauta vazia** criada por `\time` antes do `<<` num `PianoStaff`: não entra mais.
6. **Arquivos que o LilyPond recusa** (`compat.socorro`, só depois da recusa): `\paper` sem fechar e `tagline`
   com comando que não existe.
7. **Sem `\version`**: vale a mais antiga dos incluídos ou dos vizinhos de pasta.
8. **`\include` com maiúsculas trocadas** (Beethoven, Sonata 32).

## O que ficou de fora

- Quando um acorde recebe ligaduras vindas de duas vozes, uma ainda se perde (compassos 24 e 56 da giga da
  suíte francesa 5).
- As 49 falhas de compilação em peças antigas do Mutopia não foram investigadas aqui.

## Testes

`testes/test_correcao_19.py`: 11 testes, todos reprovam no conversor anterior.
