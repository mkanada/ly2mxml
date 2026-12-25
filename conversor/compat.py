"""Correções de sintaxe que o `convert-ly` não faz, em arquivos antigos do acervo.

Só mexem no que não muda as notas: chamadas de Scheme que a 2.26 removeu (oitava, feixes), a
ordem das marcas de oitava e o que o próprio `convert-ly` estraga (`\\musicLength`). Cada regra
preserva as linhas do arquivo (a numeração das mensagens do LilyPond continua valendo) e devolve o
nome dela quando dispara, para virar aviso.
"""
import re
from fractions import Fraction

# Antes do convert-ly: ele para com "Not smart enough" mesmo diante de um comentário.
ANTES = [
    ("old-relative comentado",
     re.compile(r"^(\s*%+\s*)#\(ly:set-option\s+'old-relative\)", re.M),
     lambda m: m.group(1)),
]

# Depois do convert-ly.
NOTA = r"[a-g](?:is|es|s|f|x|ih|eh|isih|eseh)*"
DEPOIS = [
    # `#(set-octavation 1)` (2.8) virou `\ottava #1`; as alturas dos eventos não mudam.
    ("set-octavation",
     re.compile(r"#\(set-octavation\s+(-?\d+)\)"),
     lambda m: f"\\ottava #{m.group(1)}"),
    # `#(override-auto-beam-setting ...)` (2.8) foi removido; só mudava os feixes.
    ("override-auto-beam-setting",
     re.compile(r"#\(override-auto-beam-setting[^\n]*\)"),
     lambda m: ""),
    # `#(revert-auto-beam-setting ...)`: o par dele, também removido.
    ("revert-auto-beam-setting",
     re.compile(r"#\(revert-auto-beam-setting[^\n]*\)"),
     lambda m: ""),
    # `#(if (equal? paper-width ...) (define system-count 12))`: o Guile 3 não aceita `define`
    # dentro de `if`; só mudava a paginação.
    ("define dentro de if no papel",
     re.compile(r"#\(if \(equal\? paper-width[^\n]*?\(define [^()\n]*\)\)"),
     lambda m: ""),
    # `\applyMusic #unfold-repeats \x` (2.8) virou `\unfoldRepeats \x`.
    ("applyMusic unfold-repeats",
     re.compile(r"\\applyMusic\s+#unfold-repeats"),
     lambda m: "\\unfoldRepeats"),
    # `f8'` (marcas de oitava depois da duração, 2.8) virou `f'8`.
    ("marcas de oitava depois da duração",
     re.compile(rf"(?<![\\\w\"-])({NOTA})(\d+\.*)([',]+)(?![\w])"),
     lambda m: f"{m.group(1)}{m.group(3)}{m.group(2)}"),
]


def _aplicar(texto, regras):
    aplicadas = []
    for nome, padrao, troca in regras:
        texto, n = padrao.subn(troca, texto)
        if n:
            aplicadas.append(f"{nome} (×{n})" if n > 1 else nome)
    return texto, aplicadas


def antes_do_convert(texto):
    """Devolve `(texto, regras aplicadas)`."""
    return _aplicar(texto, ANTES)


def depois_do_convert(texto):
    """Devolve `(texto, regras aplicadas)`."""
    return _aplicar(texto, DEPOIS)


_MUSIC_LENGTH = re.compile(r"(=\s*)\\musicLength\s+(\d+)(\.*)(?:\*(\d+)(?:/(\d+))?)?(?![\d.*/])")


def restaurar_momentos(original, convertido):
    """O convert-ly troca `#(ly:make-moment 1 4)` por `\\musicLength 4`, e a 2.26 toma esse `4`
    também como a duração corrente: em `\\set Score.measurePosition = \\musicLength 4 d[ c]` as
    notas seguintes sem número mudavam de valor (e o MIDI de conferência, que sai do arquivo já
    convertido, não acusava). Volta à forma em Scheme, que não mexe na duração corrente.

    Só o que o convert-ly pôs: num `original` que já usa `\\musicLength`, é assim que o LilyPond o lê.
    Devolve `(texto, regras aplicadas)`."""
    if "\\musicLength" in original:
        return convertido, []

    def troca(m):
        valor = Fraction(1, int(m[2])) * (2 - Fraction(1, 2 ** len(m[3])))
        valor *= Fraction(int(m[4] or 1), int(m[5] or 1))
        return f"{m[1]}#(ly:make-moment {valor})"

    return _aplicar(convertido, [("musicLength do convert-ly", _MUSIC_LENGTH, troca)])


# Correção 19: remendos para arquivos que o LilyPond recusa. Só são tentados depois da recusa
# (ver `lilypond.capturar`), então não mudam o que já converte. Nenhum deles mexe nas notas.

def _fim_dos_blocos(texto, inicio=0):
    """Percorre `texto` pulando comentários e strings. Devolve `(abertas, fim)`: as posições das
    `{` sem par e, se `inicio` for uma `{`, a posição da `}` que a fecha (ou None)."""
    abertas, i, fim = [], inicio, None
    while i < len(texto):
        if texto.startswith("%{", i):
            j = texto.find("%}", i + 2)
            i = len(texto) if j < 0 else j + 2
            continue
        ch = texto[i]
        if ch == "%":
            j = texto.find("\n", i)
            i = len(texto) if j < 0 else j
        elif ch == '"':
            i += 1
            while i < len(texto) and texto[i] != '"':
                i += 2 if texto[i] == "\\" else 1
        elif ch == "{":
            abertas.append(i)
        elif ch == "}" and abertas:
            if abertas.pop() == inicio and fim is None:
                fim = i
        i += 1
    return abertas, fim


def _sem_tagline(texto):
    """O `tagline` em markup é o rodapé da página; um que cite um campo que o `\\header` não tem
    (`\\maintainer`) derruba a compilação."""
    m = re.search(r"\btagline\s*=\s*\\markup\s*(?=\{)", texto)
    if not m:
        return texto
    _, fim = _fim_dos_blocos(texto, m.end())
    return texto if fim is None else texto[:m.start()] + "tagline = ##f" + texto[fim + 1:]


def _fechar_papel(texto):
    """`\\paper {` ou `\\layout {` sem a `}` no fim do arquivo."""
    abertas, _ = _fim_dos_blocos(texto)
    if abertas and re.search(r"\\(paper|layout)\s*$", texto[:abertas[0]]):
        return texto.rstrip("\n") + "\n" + "}\n" * len(abertas)
    return texto


SOCORRO = [("tagline removido", _sem_tagline), ("bloco de papel fechado no fim", _fechar_papel)]


def socorro(texto):
    """Devolve `(texto, regras aplicadas)`."""
    aplicadas = []
    for nome, regra in SOCORRO:
        novo = regra(texto)
        if novo != texto:
            texto = novo
            aplicadas.append(nome)
    return texto, aplicadas
