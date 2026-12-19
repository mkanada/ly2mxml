#!/usr/bin/env python3
"""Roda a régua e compara com o que se espera depois do passo: conferir_regua.py NN.

Imprime cada campo que difere e, na última linha, `REGUA DO PASSO NN: OK` (status 0) ou
`REGUA DO PASSO NN: DIFERE` (status 1). NN = 0 é a linha de base, antes do passo 01.
"""
import json
import subprocess
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
passo = int(sys.argv[1])
esperado = json.loads((AQUI / "esperado.json").read_text(encoding="utf-8"))[passo]
r = subprocess.run([sys.executable, str(AQUI / "medir.py")], capture_output=True, text=True)
sys.stderr.write(r.stderr)
if r.returncode != 0:
    sys.exit(r.returncode)
obtido = {c: int(v) for c, v in (l.split("=") for l in r.stdout.split())}
diferentes = [c for c in esperado if obtido[c] != esperado[c]]
print(" ".join(f"{c}={v}" for c, v in obtido.items()))
for c in diferentes:
    print(f"{c}: esperado {esperado[c]}, obtido {obtido[c]}")
print(f"REGUA DO PASSO {passo:02d}: " + ("DIFERE" if diferentes else "OK"))
sys.exit(bool(diferentes))
