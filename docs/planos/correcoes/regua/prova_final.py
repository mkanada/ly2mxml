#!/usr/bin/env python3
"""Prova final: mede as 50 peças que nenhum passo viu e compara com o conversor antigo.

Passa se toda peça converte e se, em cada campo de leitura, restam no máximo 2% dos erros que o
conversor antigo fazia nas mesmas peças (ou 5 erros, o que for maior). `feixes` e `avisos` só mudam a
aparência e ficam de fora. Status 0 se passou, 1 se não.
"""
import subprocess
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
FORA = {"feixes", "avisos"}


def ler(texto):
    return {c: int(v) for c, v in (l.split("=") for l in texto.split() if "=" in l)}


antes = ler((AQUI / "linha-de-base-final.txt").read_text(encoding="utf-8"))
r = subprocess.run([sys.executable, str(AQUI / "medir.py"), "--amostra", "final"], capture_output=True, text=True)
sys.stderr.write(r.stderr)
if r.returncode != 0:
    sys.exit(r.returncode)
agora, ruins = ler(r.stdout), []
for campo, n in antes.items():
    limite = None if campo in FORA else 0 if campo == "sem_saida" else max(5, n * 2 // 100)
    passou = limite is None or agora[campo] <= limite
    print(f"{campo}: {n} -> {agora[campo]}" + ("" if limite is None else f" (limite {limite})")
          + ("" if passou else "  ACIMA"))
    if not passou:
        ruins.append(campo)
print("PROVA FINAL: " + ("NAO PASSOU em " + ", ".join(ruins) if ruins else "PASSOU"))
sys.exit(bool(ruins))
