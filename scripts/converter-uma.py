#!/usr/bin/env python3
"""Converte UMA peça, confere com o MIDI do LilyPond e deixa tudo numa pasta (para o lote do app).

Uso:
    .venv/bin/python scripts/converter-uma.py ARQ.ly SAIDA/ [--metadados JSON]

Em SAIDA/ grava, por partitura convertida, `BASE[-N].musicxml` e `BASE[-N].mid` (o MIDI do
próprio LilyPond, o gabarito) e `resultado.json`:

    {"arquivo": "BASE.ly", "versao": "2.10.25", "status": "ok",
     "partituras": [{"musicxml": "BASE.musicxml", "midi": "BASE.mid", "ok": true,
                     "notas_ok": 241, "notas": 241, "avisos": []}]}

`status`: `ok` (todas as partituras batem com o MIDI), `midi-difere`, `sem-midi` (não houve MIDI
para comparar) ou `ERRO-convert`, `ERRO-lilypond`, `ERRO-sem-partitura`, `ERRO` (nada gravado;
`erro` traz a última linha da mensagem). Sai com 0 sempre que conseguiu escrever o resultado,
mesmo com erro de conversão: quem decide é o `status`.

Um `.ly` é código: o LilyPond executa o Scheme que vier nele. Rode isolado (`tool/mutopia.py` usa
`bwrap`, sem rede e com o disco só de leitura fora de SAIDA/ e do /tmp).
"""
import argparse
import json
import shutil
import sys
import tempfile
import traceback
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

TIMEOUT = 180


def converter(ly: Path, saida: Path, metadados: dict | None = None) -> dict:
    from conversor import comparacao, lilypond, pipeline

    saida.mkdir(parents=True, exist_ok=True)
    res = {"arquivo": ly.name, "versao": "", "status": "", "partituras": []}
    try:
        res["versao"] = lilypond.versao_do_arquivo(ly) or ""
    except Exception:
        pass
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        try:
            r = pipeline.converter_peca(ly, tmp, saida / f"{ly.stem}.musicxml", sem_midi=False,
                                        timeout=TIMEOUT, metadados=metadados)
        except lilypond.ErroConvertLy as e:
            return {**res, "status": "ERRO-convert", "erro": _ultima(e)}
        except lilypond.ErroLilypond as e:
            return {**res, "status": "ERRO-lilypond", "erro": "; ".join(str(e).splitlines()[1:4]) or str(e)}
        except pipeline.ErroSemPartitura as e:
            return {**res, "status": "ERRO-sem-partitura", "erro": str(e)}
        except Exception as e:                       # um erro nunca derruba o lote
            return {**res, "status": "ERRO",
                    "erro": f"{type(e).__name__}: {e} ({traceback.format_exc().splitlines()[-3].strip()})"}

        comparadas = comparacao.comparar_resultado(ly.stem, r)
        for g, c in zip(r.gravadas, comparadas):
            midi = r.midi_de(g.partitura)
            destino_midi = None
            if midi is not None and midi.exists():
                destino_midi = g.arquivo.with_suffix(".mid")
                shutil.copy2(midi, destino_midi)
            resumo = c["resumo"]
            res["partituras"].append({
                "musicxml": g.arquivo.name,
                "midi": destino_midi.name if destino_midi else None,
                "ok": c["ok"],
                "notas_ok": resumo["notas_ok"] if resumo else None,
                "notas": resumo["notas_json"] if resumo else None,
                "avisos": list(r.avisos) + list(g.avisos),
            })
    oks = [p["ok"] for p in res["partituras"]]
    res["status"] = ("sem-midi" if any(o is None for o in oks)
                     else "ok" if all(oks) else "midi-difere")
    return res


def _ultima(e) -> str:
    linhas = str(e).splitlines()
    return linhas[-1] if linhas else "convert-ly"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("arquivo", type=Path)
    ap.add_argument("saida", type=Path)
    ap.add_argument("--metadados", type=Path, metavar="JSON",
                    help="licença e origem para o <identification> (ver conversor/identificacao.py)")
    args = ap.parse_args(argv)
    if not args.arquivo.is_file():
        print(f"erro: arquivo não encontrado: {args.arquivo}", file=sys.stderr)
        return 2
    extras = json.loads(args.metadados.read_text(encoding="utf-8")) if args.metadados else None
    res = converter(args.arquivo, args.saida, extras)
    (args.saida / "resultado.json").write_text(json.dumps(res, ensure_ascii=False, indent=1),
                                               encoding="utf-8")
    print(f"{args.arquivo.name}: {res['status']}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
