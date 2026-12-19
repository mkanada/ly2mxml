#!/usr/bin/env python3
"""Compara o resumo do lote (saida/_resumo.csv) com o do último commit: nenhuma partitura pode sumir nem
passar a tocar diferente do MIDI do LilyPond. Status 0 se tudo está igual ou melhor."""
import csv
import io
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[4]
ler = lambda texto: {(l["peca"], l["p"]): l for l in csv.DictReader(io.StringIO(texto))}
antes = ler(subprocess.run(["git", "show", "HEAD:saida/_resumo.csv"], cwd=RAIZ, capture_output=True, text=True,
                           check=True).stdout)
agora = ler((RAIZ / "saida" / "_resumo.csv").read_text(encoding="utf-8"))
ruins = [f"{k[0]} p{k[1]}: midi {a['midi']} -> {agora[k]['midi'] if k in agora else 'sumiu'}"
         for k, a in antes.items() if k not in agora or agora[k]["midi"] != a["midi"]
         or agora[k]["status"].startswith("ERRO")]
print("\n".join(ruins) if ruins else f"MIDI igual nas {len(antes)} partituras")
sys.exit(bool(ruins))
