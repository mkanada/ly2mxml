#!/usr/bin/env python3
"""Gera o gabarito de uma amostra (só o arquiteto roda; o resultado fica congelado).

Uso: gerar_gabarito.py AMOSTRA.json PASTA_SAIDA
"""
import gzip
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[3]
sys.path.insert(0, str(RAIZ))


def uma(x, destino):
    from conversor import lilypond as L
    arq = RAIZ / x["arq"]
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        convertido, _ = L._atualizar(arq, tmp, arq.stem)
        env = tmp / "envelope.ly"
        env.write_text(f'\\version "2.26.0"\n\\include "{AQUI / "gabarito.ly"}"\n\\include "{convertido}"\n')
        saida = tmp / "g.jsonl"
        r = subprocess.run([str(L.BIN / "lilypond"), "-dno-print-pages", "-I", str(tmp / "incluidos"), "-I",
                            str(arq.parent), "-o", str(tmp / "x"), str(env)], capture_output=True, text=True,
                           errors="replace", env={**os.environ, "LY2MXML_GABARITO": str(saida)})
        linhas = saida.read_text().splitlines() if saida.exists() else []
        fim = sum('"s":"fim"' in l for l in linhas)
        if r.returncode or not fim:
            return f"{x['n']:02d} {arq.name} FALHOU status={r.returncode} fim={fim} {r.stderr[-600:]}"
        with open(destino / f"{x['n']:02d}.jsonl.gz", "wb") as f, gzip.GzipFile("", "wb", mtime=0, fileobj=f) as z:
            z.write(("\n".join(linhas) + "\n").encode())
        return f"{x['n']:02d} {arq.name} {len(linhas)} linhas, {fim} partitura(s)"


if __name__ == "__main__":
    amostra, destino = json.loads(Path(sys.argv[1]).read_text()), Path(sys.argv[2])
    destino.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(3) as ex:
        for l in ex.map(lambda x: uma(x, destino), amostra):
            print(l, flush=True)
