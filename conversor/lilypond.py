"""Chamar o `convert-ly` e o `lilypond` a partir do Python (passo 10).

Mesma lógica do `scripts/ly2json.sh`, sem depender de bash. O envelope e o `.ly` convertido ficam
em `tmp`, que é de quem chama; o original nunca é alterado.
"""
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from . import compat

RAIZ = Path(__file__).resolve().parent.parent
BIN = RAIZ / "ferramentas" / "lilypond" / "bin"
CAPTURA = RAIZ / "ly" / "captura.ly"


class ErroLilypondAusente(Exception):
    """O LilyPond fixado em ferramentas/ não está instalado."""


class ErroConvertLy(Exception):
    """O `convert-ly` falhou."""


class ErroLilypond(Exception):
    """O `lilypond` falhou (há linhas `error:` na mensagem)."""

    def __init__(self, mensagem, captura=None):
        super().__init__(mensagem)
        self.captura = captura


@dataclass
class Captura:
    eventos: Path                 # .eventos.jsonl
    midis: list[Path]             # na ordem das partituras (vazio se sem_midi)
    log: str                      # stderr do lilypond
    versao_original: str | None   # do \version do arquivo, antes do convert-ly
    base: str = ""
    compat: list = None           # regras de conversor/compat.py que dispararam


def versao_do_arquivo(arq: Path) -> str | None:
    texto = arq.read_text(encoding="utf-8", errors="replace")
    m = re.search(r'\\version\s*"([^"]+)"', texto)
    return m.group(1) if m else None


def midis_do_log(log: str) -> list[str]:
    """Nomes dos MIDI, na ordem em que o LilyPond os escreveu."""
    return re.findall(r"MIDI output to `(.+?)'", log)


def linhas_de_erro(log: str) -> str:
    erros = [l for l in log.splitlines() if "error:" in l.lower()]
    return "\n".join(erros) if erros else log.strip()[-2000:]


def _texto_atualizado(arq: Path, tmp: Path, base: str, de: str | None = None):
    """O texto de `arq` na sintaxe 2.26 (`convert-ly` e `compat`) e as regras aplicadas.

    Num arquivo sem `\\version`, converte a partir de `de`; sem `de`, não há o que converter."""
    texto, antes = compat.antes_do_convert(arq.read_text(encoding="utf-8", errors="replace"))
    comando = [str(BIN / "convert-ly")]
    if versao_do_arquivo(arq) is None:
        if de is None:
            texto, depois = compat.depois_do_convert(texto)
            return texto, antes + depois
        comando.append(f"--from={de}")
    original = tmp / f"{base}-original.ly"
    original.write_text(texto, encoding="utf-8")
    r = subprocess.run(comando + [str(original)], capture_output=True, text=True,
                       errors="replace")
    if r.returncode != 0:
        raise ErroConvertLy(f"convert-ly falhou para {arq.name}:\n{r.stderr.strip()}")
    convertido, momentos = compat.restaurar_momentos(texto, r.stdout)
    texto, depois = compat.depois_do_convert(convertido)
    return texto, antes + momentos + depois


def _achar(pasta: Path, nome: str):
    """O arquivo `nome` de `pasta`; na falta, um do mesmo lugar que só difira nas maiúsculas
    (há pacotes do Mutopia feitos em sistemas que não as distinguem)."""
    alvo = (pasta / nome).resolve()
    if not alvo.is_file() and alvo.parent.is_dir():
        alvo = next((a for a in sorted(alvo.parent.iterdir())
                     if a.is_file() and a.name.lower() == alvo.name.lower()), alvo)
    return alvo if alvo.is_file() and alvo.is_relative_to(pasta) else None


def _incluidos(arq: Path):
    """Os arquivos que `arq` inclui (direta ou indiretamente) e que estão na pasta dele:
    `{nome no \\include: arquivo}`. Os do próprio LilyPond ficam de fora."""
    pasta = arq.parent.resolve()
    achados, fila = {}, [arq]
    while fila:
        texto = fila.pop().read_text(encoding="utf-8", errors="replace")
        for nome in re.findall(r'^[^%\n]*\\include\s*"([^"]+)"', texto, re.M):
            alvo = _achar(pasta, nome)
            if nome not in achados and alvo and alvo != arq.resolve():
                achados[nome] = alvo
                fila.append(alvo)
    return achados


def _numeros(versao: str) -> tuple:
    return tuple(int(n) for n in re.findall(r"\d+", versao))


def _atualizar(arq: Path, tmp: Path, base: str):
    """Escreve em `tmp` a cópia de `arq` na sintaxe 2.26, e em `tmp/incluidos` a dos arquivos que
    ele inclui (chame o LilyPond com `-I tmp/incluidos` antes da pasta original).

    Devolve `(caminho da cópia, regras de compat aplicadas)`.
    """
    achados = _incluidos(arq)
    de = None
    if versao_do_arquivo(arq) is None:
        # Correção 19: o principal de um livro, ou um pedaço dele, às vezes não diz a versão;
        # vale a mais antiga das dos arquivos que ele inclui ou, na falta, das dos vizinhos de
        # pasta. Vale também para os incluídos sem `\\version`.
        versoes = [v for v in map(versao_do_arquivo, achados.values()) if v]
        if not versoes:
            vizinhos = [a for a in arq.parent.glob("*.*ly") if a.is_file()]
            versoes = [v for v in map(versao_do_arquivo, vizinhos) if v]
        de = min(versoes, key=_numeros) if versoes else None
    texto, aplicadas = _texto_atualizado(arq, tmp, base, de)
    if de:
        aplicadas.append(f"sem \\version: convertido como {de}")
    convertido = tmp / f"{base}-2.26.ly"
    convertido.write_text(texto, encoding="utf-8")
    incluidos = tmp / "incluidos"
    incluidos.mkdir(exist_ok=True)
    for k, (nome, alvo) in enumerate(achados.items()):
        # Sem `\\version` (nem a herdada do principal), o convert-ly não sabe de onde partir; só
        # vale a cópia quando o nome difere nas maiúsculas e o LilyPond não acharia o original.
        if versao_do_arquivo(alvo) is None and de is None and alvo.name == Path(nome).name:
            continue
        texto, regras = _texto_atualizado(alvo, tmp, f"{base}-incluido{k}", de)
        copia = incluidos / nome
        copia.parent.mkdir(parents=True, exist_ok=True)
        copia.write_text(texto, encoding="utf-8")
        aplicadas += [r for r in regras if r not in aplicadas]
    return convertido, aplicadas


def capturar(arq: Path, tmp: Path, sem_midi: bool = False, timeout: int | None = None,
             forcar: bool = False, sem_apojaturas: bool = False) -> Captura:
    """Roda `convert-ly` e o `lilypond` com a captura.

    Levanta `ErroConvertLy` ou `ErroLilypond`. Com `forcar`, um `lilypond` que falha mas deixou
    eventos não levanta (o chamador decide o que fazer com o `log`).
    `sem_apojaturas`: tira as apojaturas da música (gabarito de reserva, ver `pipeline`).
    """
    arq = Path(arq).resolve()
    tmp = Path(tmp)
    lilypond, convert = BIN / "lilypond", BIN / "convert-ly"
    for exe in (lilypond, convert):
        if not exe.exists():
            raise ErroLilypondAusente(
                f"{exe} não encontrado: rode scripts/instalar-lilypond.sh")
    base = arq.stem
    versao = versao_do_arquivo(arq)

    convertido, aplicadas = _atualizar(arq, tmp, base)

    # A captura antes do arquivo do usuário: o \layout com os engravers precisa existir antes.
    envelope = tmp / "envelope.ly"
    envelope.write_text(f'\\version "2.26.0"\n\\include "{CAPTURA}"\n'
                        f'\\include "{convertido}"\n', encoding="utf-8")
    eventos = tmp / f"{base}.eventos.jsonl"
    env = {**os.environ, "LY2MXML_EVENTOS": str(eventos),
           "LY2MXML_SEM_MIDI": "1" if sem_midi else "",
           "LY2MXML_SEM_APOJATURAS": "1" if sem_apojaturas else ""}

    def rodar():
        eventos.unlink(missing_ok=True)
        return subprocess.run(
            [str(lilypond), "-dno-print-pages", "-I", str(tmp / "incluidos"), "-I", str(arq.parent),
             "-o", str(tmp / base), str(envelope)],
            capture_output=True, text=True, errors="replace", env=env, timeout=timeout)

    r = rodar()
    if r.returncode != 0 or not eventos.exists():
        texto, regras = compat.socorro(convertido.read_text(encoding="utf-8"))
        if regras:
            convertido.write_text(texto, encoding="utf-8")
            aplicadas += regras
            r = rodar()
    captura = Captura(eventos, [tmp / n for n in midis_do_log(r.stderr)], r.stderr, versao,
                      base, aplicadas)
    if r.returncode != 0 and not forcar:
        raise ErroLilypond(f"lilypond falhou para {arq.name}:\n{linhas_de_erro(r.stderr)}",
                           captura)
    if not eventos.exists():
        raise ErroLilypond(f"lilypond não gerou eventos para {arq.name}:\n"
                           f"{linhas_de_erro(r.stderr)}", captura)
    return captura


def renderizar_svg(arq: Path, destino: Path, base: str | None = None) -> list[Path]:
    """Compila o `.ly` (já atualizado pelo `convert-ly`) em SVG, uma por página.

    Sem a captura: é o desenho do próprio LilyPond, para comparar com o do MusicXML (passo 17).
    Copia as páginas, em ordem, para `destino/BASE-ly-N.svg` e devolve os caminhos. O
    `-dbackend=svg` escreve `lily-1.svg`, `lily-2.svg`... (ou `lily.svg` se for uma só) e avisa
    `ignoring unsupported formats (pdf)`, que é inofensivo.
    """
    import re
    import shutil
    import tempfile

    arq = Path(arq).resolve()
    base = base or arq.stem
    destino = Path(destino)
    destino.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        convertido, _ = _atualizar(arq, tmp, base)
        r = subprocess.run([str(BIN / "lilypond"), "-dbackend=svg", "-I", str(tmp / "incluidos"),
                            "-I", str(arq.parent),
                            "-o", str(tmp / "lily"), str(convertido)],
                           capture_output=True, text=True, errors="replace")
        numeradas = sorted((int(m.group(1)), p) for p in tmp.glob("lily-*.svg")
                           if (m := re.fullmatch(r"lily-(\d+)\.svg", p.name)))
        paginas = [p for _, p in numeradas] or ([tmp / "lily.svg"] if (tmp / "lily.svg").exists()
                                                else [])
        if not paginas:
            raise ErroLilypond(f"lilypond não gerou SVG para {arq.name}:\n"
                               f"{linhas_de_erro(r.stderr)}")
        copias = []
        for n, p in enumerate(paginas, 1):
            copia = destino / f"{base}-ly-{n}.svg"
            shutil.copy2(p, copia)
            copias.append(copia)
    return copias
