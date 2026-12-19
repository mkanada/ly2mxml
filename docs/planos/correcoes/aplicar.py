#!/usr/bin/env python3
"""Aplica os blocos de um passo: aplicar.py NN (na raiz do projeto, com a árvore limpa).

Lê `NN-*.md` desta pasta. Na seção "O que fazer", cada título `### `caminho` (criar)` é seguido do
arquivo inteiro, e cada `### `caminho` (alterar)` é seguido de um bloco `diff`. Os comandos em blocos
`bash` não são rodados: são com você. Se um diff não encaixar, nada dele é aplicado e o status é 1.
"""
import re
import subprocess
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[2]


def blocos(texto):
    """`(caminho, 'criar' ou 'alterar', conteúdo)` na ordem do documento."""
    for m in re.finditer(r"^### `([^`]+)` \((criar|alterar)\)\n.*?^```\w+\n(.*?)^```$", texto, re.M | re.S):
        yield m.groups()


def main():
    arquivo, = AQUI.glob(f"{int(sys.argv[1]):02d}-*.md")
    for caminho, acao, conteudo in blocos(arquivo.read_text(encoding="utf-8")):
        alvo = RAIZ / caminho
        if acao == "criar":
            alvo.write_text(conteudo, encoding="utf-8")
        else:
            r = subprocess.run(["git", "apply", "--whitespace=nowarn", "-"], input=conteudo, text=True, cwd=RAIZ,
                               capture_output=True)
            if r.returncode != 0:
                sys.exit(f"{caminho}: o diff não encaixa\n{r.stderr}")
        print(f"{acao}: {caminho}")


if __name__ == "__main__":
    main()
